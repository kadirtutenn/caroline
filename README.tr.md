# Caroline

**Telefondan bir link paylaş. Bilgisayarın onu ikinci beynine ve yapay zekâ skill taslaklarına dönüştürsün.**

[English](README.md) · MIT lisanslı: ücretsiz kullan, değiştir, paylaş.

```text
Telefon: Paylaş → "Send to Brain"  (Android: Termux)
        │  (iPhone: iCloud Drive, Android: Syncthing)
        ▼
Mac: Caroline sayfayı, gönderiyi, diziyi veya video metnini alır
        │
        ├─ not             özetlenir, tekrarları ayıklanır, konusuna yerleşir
        ├─ okuma kartı     bir dakikada okunur, PDF olarak telefona döner
        ├─ bilgi kaydı     her araç veya fikir için kaynağıyla tek satır
        └─ skill taslağı   kaynak tekrarlanabilir bir yöntem öğretiyorsa
```

Her şey sana ait bir klasörde düz Markdown olarak durur. Obsidian ile açabilir veya istediğin yapay zekâ ajanına gösterebilirsin.

## Gerekenler

- Python 3.11+ ve [pipx](https://pipx.pypa.io) olan bir Mac (`brew install pipx && pipx ensurepath`).
- iCloud Drive'ı açık, aynı Apple hesabında bir iPhone; veya bir Android telefon.
- Bir yapay zekâ motoru: [Claude Code](https://claude.com/claude-code) (`claude`), Antigravity (`agy`) veya istemi stdin'den okuyan herhangi bir komut (örneğin yerel bir Ollama modeli).
- İsteğe bağlı: Reels ve videoları okumak için `ffmpeg`.

## Kurulum

```sh
pipx install git+https://github.com/kadirtutenn/caroline.git
caroline init
```

`init`; kasayı (`~/Caroline`) ve iki iCloud klasörünü oluşturur, PDF üretmek için kullanılan Chromium'u indirir ve hangi yapay zekâ motorunu bulduğunu yazar.

Kasayı `Desktop`, `Documents` veya `Downloads` içine koyma: macOS arka plandaki programların buraları okumasını engeller.

## Telefonu bağla

Önce Mac'te `caroline init` çalışmış olmalı; telefonun yazacağı klasörü o oluşturur. Sonra telefonuna uyan bölümü izle.

### iPhone

iPhone ile Mac aynı Apple hesabında olmalı ve ikisinde de iCloud Drive açık olmalı.

1. **Kestirmeler** uygulamasını aç, **+** ile yeni bir kestirme oluştur ve adını `Send to Brain` yap.
2. Kestirmenin **ⓘ** (Ayrıntılar) ekranında **Paylaşma Sayfası'nda Göster**'i aç. En üstte beliren giriş satırında yalnızca **URL'ler** ve **Safari web sayfaları** seçili kalsın.
3. **Metin** eylemini ekle, içine **Kestirme Girişi** değişkenini koy.
4. Altına **Metin Dosyasının Sonuna Ekle** eylemini ekle ve şöyle doldur:
   - Eklenecek içerik: bir önceki adımdaki **Metin**
   - **Klasör**: iCloud Drive içindeki `Brain-Link-Inbox`
   - **Dosya Yolu**: `links.txt` (dosya yoksa kendisi oluşur)
   - **Yeni Satır Yap**: açık
5. Mac'te arka plan servisini başlat:

```sh
caroline install
```

**Dene:** Safari'de bir yazı aç, Paylaş → `Send to Brain` de. İlk seferde iPhone izin sorarsa izin ver. Birkaç dakika içinde Dosyalar uygulamasında
`iCloud Drive/Brain Okuma Özetleri/00-Durum.pdf` görünür ve linkin orada yazar.

Ekran görüntüsü ve dosyalar için kestirme gerekmez: Paylaş → **Dosyalar'a Kaydet** ile `iCloud Drive/Brain-File-Inbox` klasörüne kaydet.

### Android

iCloud gerekmez: Termux linki bir klasöre yazar, Syncthing klasörü Mac'e taşır ve PDF'leri geri getirir.
Bu yol gerçek bir Android telefonda henüz denenmedi; geri bildirim beklenir.

1. Telefona F-Droid'den [Termux](https://f-droid.org/packages/com.termux/) ve [Syncthing-Fork](https://f-droid.org/packages/com.github.catfriend1.syncthingfork/) kur.
2. Termux'u aç, şunu çalıştır ve çıkan depolama iznini ver:

```sh
termux-setup-storage
```

3. İzin verdikten sonra Termux'a şunu yapıştır. Klasörleri ve paylaşılan linki kaydeden küçük betiği oluşturur:

```sh
mkdir -p ~/bin ~/storage/shared/Caroline/links ~/storage/shared/Caroline/files ~/storage/shared/Caroline/cards
cat > ~/bin/termux-url-opener <<'EOF'
#!/data/data/com.termux/files/usr/bin/sh
printf '%s\n' "$1" >> ~/storage/shared/Caroline/links/links.txt
EOF
chmod +x ~/bin/termux-url-opener
```

4. Mac'e Syncthing kur, sonra tarayıcıda `http://127.0.0.1:8384` adresini aç:

```sh
brew install syncthing && brew services start syncthing
```

5. İki cihazı eşleştir: telefondaki Syncthing'de yeni cihaz ekle ve Mac'in cihaz kimliğini gir (Mac'teki sayfada QR kod olarak da görünür). Mac'te gelen isteği onayla.
6. Telefondaki Syncthing'de dahili depolamadaki `Caroline` klasörünü ekleyip Mac ile paylaş. Mac'te gelen klasörü onaylarken yol olarak `~/CarolinePhone` yaz.
7. Mac'te Caroline'ı bu klasörle başlat:

```sh
export CAROLINE_READING_DIR=~/CarolinePhone/cards
caroline init --link-inbox ~/CarolinePhone/links --file-inbox ~/CarolinePhone/files
caroline install --link-inbox ~/CarolinePhone/links --file-inbox ~/CarolinePhone/files
```

**Dene:** Tarayıcıda bir yazı aç, Paylaş → **Termux** de. Birkaç dakika içinde telefonda `Caroline/cards/00-Durum.pdf` görünür ve linkin orada yazar.

- Termux yalnızca çıplak linki kabul eder. Uygulama linkin yanına metin ekliyorsa linki kopyalayıp onu paylaş.
- Eşitleme duruyorsa Android ayarlarından Syncthing için pil kısıtlamasını kaldır.
- Aşağıda `iCloud Drive/Brain Okuma Özetleri` geçen yerleri `Caroline/cards` diye oku.

### Link gelmiyorsa

1. Mac açık ve internete bağlı mı? Linkleri Mac işler; kapalıyken gönderdiklerin sırada bekler.
2. Link Mac'e ulaştı mı? iPhone'da `iCloud Drive/Brain-Link-Inbox/links.txt`, Android'de `~/CarolinePhone/links/links.txt` dosyasını Mac'te aç. Link yoksa sorun telefonda veya eşitlemededir.
3. Link dosyada varsa sorun Mac'tedir: `~/Library/Logs/Caroline` içindeki kayıtlara bak.

## Çalıştır

```sh
caroline run --dry-run   # bekleyen not sayısı; hiçbir şeyi değiştirmez, yapay zekâ çağırmaz
caroline run             # bekleyen her şeyi bir kez işler
caroline install         # arka planda sürekli çalışır
caroline uninstall       # arka plan servisini kaldırır
```

Servis kuruluyken Mac, prize takılı olduğu sürece uyumaz; böylece linkler saatlerce beklemez. Kayıtlar `~/Library/Logs/Caroline` içindedir.

## Telefondan oku ve soru sor

Dosyalar uygulamasında `iCloud Drive/Brain Okuma Özetleri` klasörünü aç:

| Öğe | Ne işe yarar |
|---|---|
| `00-Durum.pdf` | Durum sayfası: ne geldi, ne oldu, yeni skill taslakları, cevaplar |
| `21 Aralık/…pdf` | Linki gönderdiğin güne göre okuma kartları |
| `Okunanlar/` | Okuduğun PDF'i buraya sürükle; okundu sayılır |
| `Sorular.txt` | `K012 Windows'ta çalışır mı?` yaz; cevap yalnızca o kaynaktan çıkarılır ve bir sonraki durum sayfasında görünür |

## Taslaktan çalışan skill'e

Taslaklar `Skills/Taslak/<ad>.md` içine düşer. Taslak, **kaynağın iddiasıdır; denenmiş bir şey değildir**. Oku, bir kez dene; işe yarıyorsa
`~/.claude/skills/<ad>/SKILL.md` olarak şu başlıkla kaydedip Claude Code skill'i yap:

```markdown
---
name: <ad>
description: <ne zaman kullanılacağı>
---
```

Okuma adımını atlama: taslaklar senin yazmadığın web sayfalarından üretilir.

## Beyin nasıl öğrenir

- **Konular koddan ayrı veridir.** Başlangıç listesi `caroline/topics.seed.json`; değiştiğinde kasan kendi `Taxonomy/topics.json` dosyasına sahip olur.
- **Bir notu başka bir konu klasörüne taşırsan** Caroline bunu düzeltme sayar ve sonraki kararlarda örnek alır.
- **Yeni konu**, ancak en az beş not ona ihtiyaç duyuyorsa ve eski notların yeri bozulmuyorsa eklenir. `caroline rollback` sonuncuyu geri alır.
- **Yapay zekâya güvenilmez**: cevaplar doğrulanır, geçersizler reddedilir, notlar yeniden yazılmadan veya taşınmadan önce `.curate/backups` içine yedeklenir. Hiçbir şey silinmez.

## Ayarlar

| Değişken | Anlamı | Varsayılan |
|---|---|---|
| `BRAIN_STORE_PATH` | Kasa klasörü | `~/Caroline` |
| `CAROLINE_MODEL_CMD` | Kendi yapay zekâ komutun, örneğin `ollama run <model>` | `agy`, yoksa `claude` |
| `CAROLINE_LANG` | Özet ve kart dili | `Turkish` |
| `CAROLINE_READING_DIR` | PDF klasörü | `iCloud Drive/Brain Okuma Özetleri` |

`caroline install`, o anda tanımlı `CAROLINE_*` değerlerini saklar; birini değiştirirsen yeniden çalıştır.

## Gizlilik

- Kasa bilgisayarında kalır. Caroline'ın sunucusu ve telemetrisi yoktur.
- Yakalanan her sayfanın metni **seçtiğin yapay zekâ motoruna gönderilir**. İstemiyorsan yerel model kullan. Kullanım kendi planından düşer.
- X linkleri herkese açık [FxTwitter](https://github.com/FxEmbed/FxEmbed) API'siyle, Instagram açıklamaları giriş yapmadan `yt-dlp` ile okunur. Sitelerin koşullarına uy.
- Kasanı herkese açık bir repoya gönderme.

## Sınırlar

- Görsel ve sesi şimdilik yalnızca `agy` okur. Diğer motorlarda sadece görselden oluşan gönderilerin açıklaması kalır.
- Yukarıdaki Android yolu ile Windows/Linux denenmedi. `caroline watch --link-inbox <klasör>`, telefonunun metin dosyası eşitleyebildiği her klasörle çalışır.
- Küçük yerel modeller cevap doğrulamasını geçemeyebilir; not bir sonraki çalıştırmayı bekler.

## Beyni bilgisayarlar ve ajanlar arasında paylaş

[brain-os-starter](https://github.com/kadirtutenn/brain-os-starter), böyle bir kasayı MCP üzerinden yapay zekâ ajanlarına açar.
