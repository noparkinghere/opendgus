// Windows installers embed the optional controller outside the editor payload.
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

if (process.platform === "win32") {
  const cwd = fileURLToPath(new URL("../../", import.meta.url));
  const venv = path.join(cwd, ".venv", "Scripts", "python.exe");
  const python = process.env.OPENDGUS_PYTHON || (existsSync(venv) ? venv : "python");
  execFileSync(python, ["tools/build_device.py"], { cwd, stdio: "inherit" });
}
