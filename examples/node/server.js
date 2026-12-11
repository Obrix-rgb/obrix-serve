// obrix-serve Node.js örneği — bağımlılık yok (yalnız node çekirdeği).
const http = require('http');
const PORT = parseInt(process.env.PORT || '8000', 10);
const HOST = process.env.HOST || '0.0.0.0';

const server = http.createServer((req, res) => {
  if (req.url === '/saglik') {
    res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8' });
    return res.end('ok');
  }
  const html = `<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Node örneği</title></head>
<body style="background:#0e1116;color:#d7dee7;font:16px/1.6 system-ui,sans-serif;
display:grid;place-items:center;min-height:100vh;margin:0">
<main style="max-width:34rem;padding:2rem"><h1>Node.js çalışıyor</h1>
<p>İstenen yol: <code>${req.url}</code></p>
<p>Süreç: ${process.version} · ${new Date().toISOString()}</p></main></body></html>`;
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
  res.end(html);
});

server.listen(PORT, HOST, () => console.log(`node örneği ${HOST}:${PORT}`));
