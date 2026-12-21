# Caroline

**Telefondan bir link paylaş. Bilgisayarın onu ikinci beynine ve yapay zekâ skill taslaklarına dönüştürsün.**

[English](README.md) · MIT lisanslı: ücretsiz kullan, değiştir, paylaş.

```text
iPhone: Paylaş → "Send to Brain"
        │  (iCloud Drive klasörü)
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

- Python 3.11+ ve iCloud Drive olan bir Mac, aynı Apple hesabında bir iPhone.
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

iPhone'daki **Kestirmeler** uygulamasında `Send to Brain` adlı bir kestirme oluştur:

1. Ayrıntılarında **Paylaşma Sayfasında Göster**'i aç; **URL'ler** ve **Safari web sayfaları**nı kabul et.
2. **Metin** eylemi ekle, içine **Kestirme Girdisi**'ni koy.
3. **Metin Dosyasına Ekle** eylemini ekle; dosya olarak iCloud Drive'daki `Brain-Link-Inbox/links.txt`'yi seç.

Artık her uygulamada Paylaş → `Send to Brain` yeterli. Ekran görüntüsü ve dosyaları `iCloud Drive/Brain-File-Inbox` klasörüne kaydet.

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
- Android ile Windows/Linux denenmedi. `caroline watch --link-inbox <klasör>`, telefonunun metin dosyası eşitleyebildiği her klasörle çalışır; Syncthing gibi bir araç iş görmelidir.
- Küçük yerel modeller cevap doğrulamasını geçemeyebilir; not bir sonraki çalıştırmayı bekler.

## Beyni bilgisayarlar ve ajanlar arasında paylaş

[brain-os-starter](https://github.com/kadirtutenn/brain-os-starter), böyle bir kasayı MCP üzerinden yapay zekâ ajanlarına açar.
