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

// Collects the scripts and stylesheets that don't load, and the errors that nothing catches.
class Watch {
  constructor(page) {
    this.reasons = new Set();
    this.waiting = new Set();
    page.on("pageerror", (error) => this.addError(error));
    page.on("request", (request) => {
      if (NEEDED.has(request.resourceType())) this.waiting.add(request);
    });
    page.on("requestfinished", (request) => this.waiting.delete(request));
    page.on("requestfailed", (request) => {
      this.waiting.delete(request);
      const { errorText } = request.failure();
      // The browser drops a script itself when the page goes on to another address.
      if (errorText !== "net::ERR_ABORTED") this.addUnloaded(request, errorText);
    });
    page.on("response", (response) => {
      const type = response.headers()["content-type"] ?? "";
      if (response.status() >= 400) {
        this.addUnloaded(response.request(), `status ${response.status()}`);
      } else if (response.ok() && type.startsWith("text/html")) {
        // Many apps answer an address they don't have with their HTML page and status 200.
        this.addUnloaded(response.request(), "its address gave an HTML page");
      }
    });
  }

  addError(error) {
    const place = (error.stack ?? "").split("\n").find((line) => /^\s*at /.test(line));
    const where = place ? ` (${place.trim()})` : "";
    this.reasons.add(`The page's code threw an error: ${error.message}${where}`);
  }

  addUnloaded(request, why) {
    const kind = request.resourceType();
    if (NEEDED.has(kind)) this.reasons.add(`A ${kind} didn't load: ${request.url()} (${why})`);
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

  let response;
  try {
    response = await page.goto(address, { waitUntil: "commit", timeout: limit });
  } catch (error) {
    if (isTimeout(error)) return [`The address gave no answer within ${limit / 1000} seconds.`];
    const [failure] = error.message.match(/net::ERR_\w+/) ?? [];
    if (!failure || NO_NETWORK.test(failure)) throw error;
    return [`The address gave no page: ${failure}`];
  }
  if (response.status() >= 400) {
    watch.reasons.add(`The address gave the error status ${response.status()}.`);
  }

  if (await ended(page.waitForLoadState("load", { timeout: left() }))) {
    // An app often gets its data, and draws with it, after the load event.
    await ended(page.waitForLoadState("networkidle", { timeout: left() }));
  } else {
    for (const request of watch.waiting) {
      watch.addUnloaded(request, `no answer within ${limit / 1000} seconds`);
    }
  }

  let why = await whyNothingShows();
  while (why && Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 250));
    why = await whyNothingShows();
  }
  if (why) watch.reasons.add(`The page shows nothing: ${why}.`);
  return [...watch.reasons];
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
