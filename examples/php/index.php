<?php
// obrix-serve PHP örneği: sayfa her yenilendiğinde sayaç artar (JSON dosyası).
declare(strict_types=1);

$sayac = __DIR__ . '/sayac.json';
$adet = 0;
if (is_file($sayac)) {
    $adet = (int) (json_decode((string) file_get_contents($sayac), true)['adet'] ?? 0);
}
$adet++;
@file_put_contents($sayac, json_encode(['adet' => $adet]));

function e(string $s): string { return htmlspecialchars($s, ENT_QUOTES, 'UTF-8'); }
?>
<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PHP örneği — obrix-serve</title>
<style>
  body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0e1116;color:#d7dee7;
       font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
  main{max-width:38rem;padding:2rem}
  h1{margin:0 0 .4rem;font-size:1.5rem}
  .sayi{font-size:2.2rem;font-weight:700;color:#58a6ff}
  table{border-collapse:collapse;margin-top:1rem;font-size:.9rem}
  td{padding:.15rem 1rem .15rem 0;color:#8b98a8}
  td+td{color:#d7dee7}
  code{background:#161b22;border:1px solid #26303b;border-radius:6px;padding:.05rem .35rem}
</style>
</head>
<body>
<main>
  <h1>PHP çalışıyor</h1>
  <p>Bu sayfa <span class="sayi"><?= $adet ?></span>. kez görüntülendi.</p>
  <table>
    <tr><td>PHP sürümü</td><td><?= e(PHP_VERSION) ?></td></tr>
    <tr><td>SAPI</td><td><?= e(PHP_SAPI) ?></td></tr>
    <tr><td>Sunucu değişkeni</td><td><?= e($_SERVER['SERVER_SOFTWARE'] ?? '-') ?></td></tr>
    <tr><td>İstek yolu</td><td><code><?= e(parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?? '/') ?></code></td></tr>
    <tr><td>İstemci</td><td><?= e($_SERVER['REMOTE_ADDR'] ?? '-') ?></td></tr>
  </table>
</main>
</body>
</html>
