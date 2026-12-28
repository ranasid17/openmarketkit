// These standalone checks launch browsers, fixture servers and CLI children.
// Clear both variables before importing any launchers, including Playwright.
delete process.env.MASSIVE_API_KEY;
delete process.env.POLYGON_API_KEY;
