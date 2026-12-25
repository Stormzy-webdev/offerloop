// Last step of `npm run build:demo`: run the leak guard (scripts/check_demo_build.py) on dist-demo.
// It uses the backend's Python when there is one, because reading the sample PDFs needs pypdf.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";

const at = (path) => fileURLToPath(new URL(path, import.meta.url));
const venv = at("../../backend/.venv/Scripts/python.exe");
const python = existsSync(venv) ? venv : "python";
const result = spawnSync(python, ["-X", "utf8", at("../../scripts/check_demo_build.py"), at("../dist-demo")], { stdio: "inherit" });
process.exit(result.status ?? 1);
