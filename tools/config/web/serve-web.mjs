/**
 * 工作台本地服务。
 *
 * 提供两件事：
 *   1. 静态托管构建产物（dist/web）
 *   2. 映射表接口（/maps/*.json），供页面 fetch
 *
 * 只监听本机。不做写文件：页面里的「导出」只预览，
 * 真正写盘仍走命令行 export。
 */
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, resolve } from "node:path";

const ROOT = resolve(import.meta.dirname, "..");
const DIST = join(ROOT, "dist/web");
const MAPS = join(ROOT, "config");
const HOST = "127.0.0.1";
const PORT = Number(process.env.PORT ?? 5174);

/** 扩展名 → MIME。 */
const MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
};

function send(res, code, body, type = "text/plain; charset=utf-8") {
    res.writeHead(code, { "Content-Type": type });
    res.end(body);
}

function serveFile(res, path) {
    if (!existsSync(path) || !statSync(path).isFile()) {
        send(res, 404, "找不到文件");
        return;
    }
    const type = MIME[extname(path)] ?? "application/octet-stream";
    res.writeHead(200, { "Content-Type": type });
    createReadStream(path).pipe(res);
}

const server = createServer((req, res) => {
    const url = new URL(req.url ?? "/", `http://${HOST}:${PORT}`);
    const pathname = decodeURIComponent(url.pathname);

    // 映射表：从 config/ 读，避免页面需要知道文件系统。
    if (pathname.startsWith("/maps/")) {
        const name = pathname.slice("/maps/".length);
        if (name === "sheet-map.json" || name === "field-map.json") {
            serveFile(res, join(MAPS, name));
            return;
        }
        send(res, 404, "没有这个映射表");
        return;
    }

    // 静态资源。根路径回 index.html。
    const relative = pathname === "/" ? "index.html" : pathname.replace(/^\//, "");
    const target = join(DIST, relative);
    // 防目录穿越。
    if (!target.startsWith(DIST)) {
        send(res, 403, "路径不合法");
        return;
    }
    if (existsSync(target) && statSync(target).isFile()) {
        serveFile(res, target);
        return;
    }
    // 单页应用：未知路径回 index.html。
    serveFile(res, join(DIST, "index.html"));
});

if (!existsSync(join(DIST, "index.html"))) {
    console.error(`没有找到 ${join(DIST, "index.html")}`);
    console.error("先构建：cd tools/config/web && npx vite build");
    process.exit(1);
}

server.listen(PORT, HOST, () => {
    console.log(`导表工作台：http://${HOST}:${PORT}/`);
    console.log(`静态目录：${DIST}`);
    console.log("Ctrl+C 退出。");
});
