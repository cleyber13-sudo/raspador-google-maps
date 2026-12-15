// PM2: `pm2 start deploy/ecosystem.config.cjs` (rodar dentro da pasta SDR_Bot)
// Dois processos: uma tela virtual (Xvfb) e o servidor, que abre o Chrome nela.
// O Maps mostra bem menos empresas ao Chrome sem janela; por isso a tela virtual.
const path = require("path");
const root = path.resolve(__dirname, "..");
const DISPLAY = process.env.RASPADOR_DISPLAY || ":99";

module.exports = {
  apps: [
    {
      name: "raspador-tela",
      script: "/usr/bin/Xvfb",
      args: `${DISPLAY} -screen 0 1366x900x24 -nolisten tcp`,
      interpreter: "none",
      autorestart: true,
    },
    {
      name: "raspador",
      cwd: root,
      script: path.join(root, "venv/bin/python"),
      args: "server.py",
      interpreter: "none",
      autorestart: true,
      kill_timeout: 10000,
      env: { DISPLAY, HOST: "127.0.0.1", PORT: "5000", PYTHONUNBUFFERED: "1" },
    },
  ],
};
