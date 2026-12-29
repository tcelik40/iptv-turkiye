# Otomatik Güncellenen Türkiye IPTV Listesi (`tcelik40/iptv-turkiye`)

Bu özel (Private) depo **her 3 saatte bir** GitHub Actions üzerinde otomatik çalışarak:
1. Türkiye'deki büyük kanalların (**NOW, Kanal D, Teve2, CNN Türk, Show TV, Habertürk, HT Spor, TV8, Kral Pop** vb.) resmi canlı yayın sayfalarından **taze güvenlik anahtarlı (`token` / `st`)** `.m3u8` adreslerini çeker.
2. `iptv-org` ve resmi TRT yayınlarıyla birleştirip **tüm kanalları tek tek canlı test eder**, süresi dolmuş veya çalışmayan linkleri eler.
3. Güncel **`turkiye_ulusal_ozet.m3u`** (96 ana kanal) ve **`turkiye_iptv.m3u`** (156 kanal) dosyalarını otomatik kaydeder.

## Dosyalar

- **`turkiye_ulusal_ozet.m3u`**: Yerel kanallar hariç ana ulusal, haber, spor, belgesel, müzik ve çocuk kanalları.
- **`turkiye_iptv.m3u`**: Yerel kanallar dahil tüm çalışan Türkiye kanalları.
- **`liste_guncelle.py`**: Canlı token çekici ve yayın doğrulayıcı Python aracı.
- **`.github/workflows/guncelle.yml`**: Her 3 saatte bir çalışan GitHub Actions otomasyonu.

## Manuel Güncelleme Tetikleme

GitHub üzerinde üstteki **Actions** sekmesine girip sol taraftan **IPTV Listesini Otomatik Guncelle** iş akışını seçerek sağdaki **Run workflow** butonuyla istediğiniz an anlık güncelleme de başlatabilirsiniz.

## Smart TV Erişimi Hakkında Not (Private Depo)

Depo **Private (Özel)** olduğunda GitHub, `raw.githubusercontent.com` linklerini şifresiz dış erişime kapatır:
- **Bilgisayar / Telefon:** GitHub'dan güncel `.m3u` dosyasını indirip VLC ile doğrudan açabilirsiniz.
- **Samsung Smart TV (SS IPTV / OttPlayer):** TV uygulamaları GitHub şifresi giremediği için sabit URL ile otomatik çekmesini isterseniz ya depoyu **Gizli Gist (Secret Gist — profilinizde ve aramalarda görünmeyen gizli link)** ile eşleyebiliriz ya da GitHub'dan aldığınız geçici `?token=...` Raw linkini kullanabilirsiniz.
