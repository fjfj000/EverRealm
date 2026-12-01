/**
 * 工作台的 vite 配置。
 *
 * 打成单文件 HTML：所有 js 与 css 内联进去，双击即可用，不依赖本地服务。
 * 这是「网页可视化执行」的核心诉求——策划拿到一个 html 就能开。
 *
 * 映射表也从 config/ 内联进产物，页面不再 fetch。
 */
import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";
import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";

/** 把映射表塞进构建，页面从全局变量读。 */
function inlineMaps() {
    return {
        name: "inline-maps",
        transformIndexHtml(html: string) {
            const dir = resolve(__dirname, "../config");
            const read = (name: string): string => {
                const path = resolve(dir, name);
                return existsSync(path) ? readFileSync(path, "utf8") : "{}";
            };
            const script = `<script>
window.__SHEET_MAP__ = ${read("sheet-map.json")};
window.__FIELD_MAP__ = ${read("field-map.json")};
</script>`;
            return html.replace("</head>", `${script}\n</head>`);
        },
    };
}

export default defineConfig({
    root: resolve(__dirname),
    plugins: [inlineMaps(), viteSingleFile({ removeViteModuleLoader: true })],
    build: {
        outDir: resolve(__dirname, "../dist/web"),
        emptyOutDir: true,
        // 单文件模式下不需要拆包。
        assetsInlineLimit: 100_000_000,
        cssCodeSplit: false,
        rollupOptions: {
            output: {
                inlineDynamicImports: true,
            },
        },
    },
    server: {
        port: 5174,
    },
});
