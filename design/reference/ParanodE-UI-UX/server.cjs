const http = require("http"),
  fs = require("fs"),
  path = require("path");
http
  .createServer((q, s) => {
    const p = path.resolve(
      __dirname,
      "." +
        (q.url === "/"
          ? "/index.html"
          : decodeURIComponent(q.url.split("?")[0]))
    );
    if (!p.startsWith(__dirname + path.sep)) {
      s.writeHead(403);
      return s.end("Forbidden");
    }
    fs.readFile(p, (e, d) => {
      const types = {
        ".js": "text/javascript",
        ".css": "text/css",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".json": "application/json",
        ".html": "text/html",
      };
      s.writeHead(e ? 404 : 200, {
        "Content-Type": types[path.extname(p)] || "application/octet-stream",
        "Cache-Control": "no-store",
      });
      s.end(e ? "Not found" : d);
    });
  })
  .listen(4173, "127.0.0.1", () =>
    console.log("ParanodE OS http://localhost:4173")
  );
