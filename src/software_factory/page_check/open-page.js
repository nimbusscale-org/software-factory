// Opens an address in Chromium, and prints each reason its page is broken, as a JSON list of strings.
// It exits with another status than 0 when it couldn't check the page.
//
//   NODE_PATH="$(npm root --global)" node open-page.js <address> <load time limit in seconds>

const { chromium, errors } = require("playwright");

// The browser's errors for a machine with no working network. They say nothing about the app.
const NO_NETWORK = /ERR_(NAME_NOT_RESOLVED|INTERNET_DISCONNECTED|NETWORK_CHANGED|ADDRESS_UNREACHABLE)/;
const NEEDED = new Set(["script", "stylesheet"]);

const isTimeout = (error) => error instanceof errors.TimeoutError;

function within(milliseconds, promise) {
  let timer;
  const timeout = new Promise((_, reject) => {
    const error = new errors.TimeoutError(`Nothing after ${milliseconds} ms`);
    timer = setTimeout(() => reject(error), milliseconds);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

// Whether the wait ended before its time limit.
async function ended(wait) {
  try {
    await wait;
    return true;
  } catch (error) {
    if (!isTimeout(error)) throw error;
    return false;
  }
}

// Runs in the page, and tells `couldntUse` of each script or stylesheet of the page that the browser
// couldn't use. The browser refuses some, such as a module script with a wrong content type, without
// failing the request.
function tellOfUnusedFiles() {
  // An error of an element reaches the window only in the capture phase.
  const tell = ({ target }) => {
    if (target instanceof HTMLScriptElement && target.getAttribute("src")) {
      window.couldntUse("script", target.src);
    } else if (target instanceof HTMLLinkElement && target.relList.contains("stylesheet")) {
      window.couldntUse("stylesheet", target.href);
    }
  };
  if (window === window.top) window.addEventListener("error", tell, true);
}

// A request's own address never has a fragment, while the browser's log and an element keep it.
const withoutFragment = (address) => address.split("#", 1)[0];

// The address the page asked for, before any redirect.
function askedAddress(request) {
  let first = request;
  while (first.redirectedFrom()) first = first.redirectedFrom();
  return first.url();
}

// Collects what breaks the page. It leaves out a page embedded in a frame, which isn't the app's page.
class Watch {
  constructor(page) {
    this.page = page;
    this.found = new Set();
    // Each script or stylesheet that didn't load, by its address, so it's reported once.
    this.unloaded = new Map();
    this.unused = new Map();
    this.wrongTypeStylesheets = [];
    // The page's request for each script, by the script's address after any redirect.
    this.scripts = new Map();
    this.workerScripts = new Set();
    this.refusedScripts = new Set();
    // When the page asked for each script or stylesheet, while it has no answer.
    this.waiting = new Map();
    page.on("request", (request) => {
      if (!this.isNeeded(request)) return;
      this.waiting.set(request, Date.now());
      if (request.resourceType() === "script") this.scripts.set(request.url(), request);
    });
    page.on("requestfinished", (request) => this.waiting.delete(request));
    page.on("requestfailed", (request) => {
      this.waiting.delete(request);
      const { errorText } = request.failure();
      // The browser drops a request itself when the page goes on to another address.
      if (errorText !== "net::ERR_ABORTED") this.addFailure(request, errorText);
    });
    page.on("response", (response) => {
      const status = response.status();
      if (status >= 400) this.addFailure(response.request(), `status ${status}`);
      const type = response.headers()["content-type"]?.split(";")[0].trim().toLowerCase();
      if (response.ok() && type && type !== "text/css") {
        const request = response.request();
        if (request.resourceType() === "stylesheet") {
          this.wrongTypeStylesheets.push({ request, address: response.url(), type });
        }
      }
    });
  }

  async start(devtools) {
    await this.page.exposeFunction("couldntUse", (kind, address) => {
      this.unused.set(withoutFragment(address), kind);
    });
    await this.page.addInitScript(tellOfUnusedFiles);
    const { frameTree } = await devtools.send("Page.getFrameTree");
    const frames = new Map();
    devtools.on("Runtime.executionContextCreated", ({ context }) => {
      frames.set(context.id, context.auxData?.frameId);
    });
    // Playwright's own event for an error doesn't say which frame it's from.
    devtools.on("Runtime.exceptionThrown", ({ exceptionDetails }) => {
      const frame = frames.get(exceptionDetails.executionContextId) ?? frameTree.frame.id;
      if (frame === frameTree.frame.id) this.addError(exceptionDetails);
    });
    await devtools.send("Runtime.enable");
    // For a module that another one imports, only the browser's log names the refused file. The error
    // event is the importing element's, and an inline script has no address.
    devtools.on("Log.entryAdded", ({ entry }) => {
      if (entry.text.startsWith("Failed to load module script")) {
        this.refusedScripts.add(withoutFragment(entry.url));
      }
    });
    await devtools.send("Log.enable");
    // Only a worker's own script has no loader.
    devtools.on("Network.requestWillBeSent", ({ type, loaderId, request }) => {
      if (type === "Script" && !loaderId) this.workerScripts.add(request.url);
    });
    await devtools.send("Network.enable");
  }

  isOfThePage(request) {
    // A service worker's request has no frame.
    return !request.serviceWorker() && request.frame() === this.page.mainFrame();
  }

  isNeeded(request) {
    return NEEDED.has(request.resourceType()) && this.isOfThePage(request);
  }

  addError({ text, exception, url, lineNumber }) {
    const thrown = exception?.description ?? String(exception?.value ?? text);
    const lines = thrown.split("\n");
    const place = lines.find((line) => /^\s*at /.test(line))?.trim();
    const message = lines.filter((line) => !/^\s*at /.test(line)).join(" ");
    const where = place ?? (url ? `at ${url}:${lineNumber + 1}` : "");
    this.found.add(`The page's code threw an error: ${message}${where && ` (${where})`}`);
  }

  addFailure(request, why) {
    if (this.isNeeded(request)) {
      const address = askedAddress(request);
      const reason = `A ${request.resourceType()} didn't load: ${address} (${why})`;
      if (!this.unloaded.has(address)) this.unloaded.set(address, reason);
    } else if (request.isNavigationRequest() && this.isOfThePage(request)) {
      this.found.add(`The address ${request.url()} gave no working page (${why}).`);
    }
  }

  // An app that goes on asking for scripts always has one that was asked for a moment ago, so only
  // one that has waited long counts. The browser doesn't always say that a worker's script got its
  // answer, so none of those count.
  addWaiting(milliseconds) {
    for (const [request, asked] of this.waiting) {
      if (Date.now() - asked >= milliseconds && !this.workerScripts.has(request.url())) {
        this.addFailure(request, `no answer after ${milliseconds / 1000} seconds`);
      }
    }
  }

  // The browser refuses a stylesheet of a wrong type with no error event. It takes one only from the
  // page's own origin, for a page with no doctype.
  async addRefusedStylesheets(milliseconds) {
    if (this.wrongTypeStylesheets.length === 0) return;
    let lenientOrigin = null;
    const read = this.page.evaluate(() => [document.compatMode, location.origin]);
    await ended(
      within(milliseconds, read).then(([mode, origin]) => {
        if (mode === "BackCompat") lenientOrigin = origin;
      }),
    );
    for (const { request, address, type } of this.wrongTypeStylesheets) {
      if (new URL(address).origin !== lenientOrigin) {
        this.addFailure(request, `its content type is ${type}`);
      }
    }
  }

  reasons() {
    for (const address of this.refusedScripts) {
      const request = this.scripts.get(address);
      if (request) this.addFailure(request, "the browser refused its content type");
    }
    for (const [address, kind] of this.unused) {
      if (!this.unloaded.has(address)) {
        const why = "the browser couldn't use it, or a file it imports";
        this.unloaded.set(address, `A ${kind} didn't load: ${address} (${why})`);
      }
    }
    return [...this.found, ...this.unloaded.values()];
  }
}

// `canvas` is a page of its own, since the app's page can forbid what this does.
async function isOneColor(canvas, png) {
  return canvas.evaluate(async (data) => {
    const image = new Image();
    image.src = `data:image/png;base64,${data}`;
    await image.decode();
    const { width, height } = image;
    const context = new OffscreenCanvas(width, height).getContext("2d");
    context.drawImage(image, 0, 0);
    const pixels = new Uint32Array(context.getImageData(0, 0, width, height).data.buffer);
    return pixels.every((pixel) => pixel === pixels[0]);
  }, png);
}

async function reasonsPageIsBroken(browser, address, limit) {
  const canvas = await browser.newPage();
  const page = await browser.newPage();
  const devtools = await page.context().newCDPSession(page);
  const watch = new Watch(page);
  await watch.start(devtools);
  const deadline = Date.now() + limit;
  // Playwright takes a timeout of 0 as no limit.
  const left = () => Math.max(deadline - Date.now(), 1);
  // Hands back why the page shows nothing, or null when it shows something.
  //
  // It isn't Playwright's own screenshot, which waits for each font, so a font that never comes would
  // fail it.
  const whyNothingShows = async () => {
    let screenshot;
    try {
      screenshot = await within(limit, devtools.send("Page.captureScreenshot"));
    } catch (error) {
      // A page whose code never ends gives no screenshot either. The browser is still there then.
      if (!browser.isConnected()) throw error;
      return "the browser got no screenshot of it";
    }
    return (await isOneColor(canvas, screenshot.data)) ? "a screenshot of it is all one color" : null;
  };

  try {
    await page.goto(address, { waitUntil: "commit", timeout: limit });
  } catch (error) {
    if (isTimeout(error)) return [`The address gave no answer within ${limit / 1000} seconds.`];
    const [failure] = error.message.match(/net::ERR_\w+/) ?? [];
    if (!failure || NO_NETWORK.test(failure)) throw error;
    return [`The address gave no page: ${failure}`];
  }

  try {
    // An app often gets its data, and draws with it, after the load event.
    const isQuiet =
      (await ended(page.waitForLoadState("load", { timeout: left() }))) &&
      (await ended(page.waitForLoadState("networkidle", { timeout: left() })));
    if (!isQuiet) watch.addWaiting(limit / 2);
    await watch.addRefusedStylesheets(limit / 2);

    let why = await whyNothingShows();
    while (why && Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 250));
      why = await whyNothingShows();
    }
    if (why) watch.found.add(`The page shows nothing: ${why}.`);
  } catch (error) {
    // The page's code can crash its tab, such as when it uses up the memory.
    if (!/crashed/i.test(error.message)) throw error;
    watch.found.add("The page shows nothing: its tab crashed.");
  }
  return watch.reasons();
}

async function main() {
  const [address, seconds] = process.argv.slice(2);
  const browser = await chromium.launch();
  try {
    const reasons = await reasonsPageIsBroken(browser, address, Number(seconds) * 1000);
    console.log(JSON.stringify(reasons));
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 2;
});
