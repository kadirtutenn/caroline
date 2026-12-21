# Caroline

**Telefondan bir link paylaş. Bilgisayarın onu ikinci beynine ve yapay zekâ skill taslaklarına dönüştürsün.**

[![tests](https://github.com/kadirtutenn/caroline/actions/workflows/tests.yml/badge.svg)](https://github.com/kadirtutenn/caroline/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

[English](README.md) · [Kurulum](#kurulum) · [Telefonu bağla](#telefonu-bağla) · [Yapay zekâ ajanından kullan](#yapay-zekâ-ajanından-kullan-mcp) · [Mimari](#mimari) · [Gizlilik](#gizlilik)

![Telefondan paylaşılan link Mac'te alınır, konusuna yerleştirilir, damıtılır ve bir dakikalık okuma kartı olarak telefona döner](docs/images/hero-tr.png)

<sub>Telefonlar çizim; karttaki metin, Caroline'ın [bu yazı](https://jvns.ca/blog/2022/12/08/a-debugging-manifesto/) için gerçekten yazdığı metin.</sub>

Sonra okumak için link kaydediyor, sonra hiç açmıyorsun. Caroline onları senin yerine okur ve dört şey geri verir:

| | Eline ne geçer |
|---|---|
| **Okuma kartı** | Bir dakikada okunur, PDF olarak telefona döner |
| **Not** | Özetlenir, tekrarları ayıklanır, konusuna yerleşir |
| **Bilgi kaydı** | Her araç veya fikir için kaynağına bağlı tek satır |
| **Skill taslağı** | Kaynak tekrarlanabilir bir yöntem öğretiyorsa, Claude Code skill'ine çevirebileceğin bir taslak |

Her şey sana ait bir klasörde düz Markdown olarak durur. [Obsidian ile açabilir](#obsidianda-gez) veya [bir yapay zekâ ajanına aratabilirsin](#yapay-zekâ-ajanından-kullan-mcp).

## Gerçek bir çalıştırma

Tek link; alınması, yerleştirilmesi ve yazılması `agy` ile 18 saniye sürdü. Ortaya çıkan sayfalar:

| Okuma kartı | Durum sayfası |
|---|---|
| ![Nedir, Nasıl çalışır ve Sana ne katar bölümleri olan okuma kartı](docs/images/card.png) | ![Linki, konusunu ve kartının hazır olduğunu gösteren durum sayfası](docs/images/status.png) |

## Obsidian'da gez

[Obsidian](https://obsidian.md)'da **Open folder as vault** seçeneğiyle `~/Caroline` klasörünü aç. Bu görüntü, altı linkle ve İngilizce çıktıyla (`CAROLINE_LANG=English`) oluşturulan bir kasadan:

![Solda kasa klasörleri, sağda açık bir not: özet, ana noktalar, adlar, notun cevapladığı sorular ve kaynağın linki](docs/images/obsidian.png)

Notlar kaynağına, konusuna ve kartına bağlıdır; grafik kendiliğinden dolar. Bu da her gün kullanılan, birbirine bağlı 1.129 notluk bir kasa:

![Mavi, turuncu, yeşil ve pembe nokta kümelerinden oluşan Obsidian grafiği](docs/images/obsidian-graph.png)

<sub>Mavi: bilgi · turuncu: okuma kartları · yeşil: skill'ler · pembe: hobiler. Renkler Obsidian'ın grafik ayarlarından verildi.</sub>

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

## Yapay zekâ ajanından kullan (MCP)

[brain-os-starter](https://github.com/kadirtutenn/brain-os-starter), böyle bir kasa için küçük bir MCP sunucusudur. Ajanın bir soru sorar; eşleşen notları, her birinin geldiği dosyayla birlikte alır:

![Ajan hata ayıklama hakkında bir soruyla brain_context aracını çağırır; kasa iki not ve bir skill taslağıyla, dosya yollarını göstererek cevap verir](docs/images/mcp.png)

<sub>Yukarıdaki İngilizce kasadan alınan gerçek cevabın kısaltılmış hali.</sub>

Bunu Mac'te çalıştır. Bir token üretir, sunucuyu Claude Code'a ekler ve başlatır; kullandığın sürece pencere açık kalsın:

```sh
git clone https://github.com/kadirtutenn/brain-os-starter.git && cd brain-os-starter
TOKEN="$(openssl rand -hex 32)"
( umask 077; mkdir -p ~/.brain-runtime; echo "sha256\$$(printf '%s' "$TOKEN" | shasum -a 256 | cut -d' ' -f1):me:user" > ~/.brain-runtime/caroline.tokens )
claude mcp add --scope user --transport http caroline http://127.0.0.1:8848/mcp --header "Authorization: Bearer $TOKEN"
BRAIN_STORE_PATH=~/Caroline BRAIN_TOKEN_FILE=~/.brain-runtime/caroline.tokens mcp/install.sh --run
```

Sonra Claude Code'a örneğin şunu sor: *"Kasamda ara: takıldığım bir hatayı nasıl ayıklamalıyım?"*

| Araç | Ne yapar |
|---|---|
| `brain_context` | Soruyla eşleşen notları belirli bir boyut sınırı içinde bulur |
| `brain_expand` | Bulunan bir notun devamını açar |
| `search` | Eşleşen notları tek satırlık açıklamayla listeler |

HTTP sunucusuna başlıkla (header) bağlanabilen her MCP istemcisi aynı adresi kullanabilir. Sunucu yalnızca kendi Mac'inden erişilebilir.
Kasaya yazan araçları da vardır ve notlar web sayfalarından gelen metin içerir; bu yüzden yalnızca güvendiğin ajanları bağla.

## Mimari

Caroline, bir Markdown klasörünün etrafında çalışan küçük aşamalardan oluşan bir zincirdir. Caroline'ın kendisinde sunucu ve veritabanı yoktur.

![Telefon bir link paylaşır; Mac'te watcher, phone_links, media, curate, reading, questions ve phone aşamalarından geçer, hepsi Markdown kasası üzerinde çalışır; kartlar telefona döner. Yapay zekâya media, curate, reading ve questions sorar.](docs/images/architecture-tr.png)

Aşamalar birbirinden bağımsızdır: biri hata verirse diğerleri yine çalışır, notlar bir sonraki çalıştırmayı bekler.

### Bir not nasıl saklanır

Bir link, bir Markdown dosyası olur. Dosya, bilgiyi Markdown olarak tutmak için açık bir biçim olan [Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md) (OKF) başlığıyla başlar; böylece başka araçlar kasanı Caroline olmadan da okuyabilir:

![Üç bölümlü gerçek bir not: tür, açıklama, etiket, kaynak, konu ve karar içeren başlık bilgisi; yapay zekânın yazdığı özet; kaynak linki ve alınan metin](docs/images/note-tr.png)

`type`, dosyanın türünü söyler. Paylaşılan linkten gelen notlar, hangi konuya yerleşirse yerleşsin `Inbox` olarak kalır.

Diğer dosyalar bu notu gösterir; her bilgi, kart ve skill taslağı böylece kaynağına kadar izlenebilir:

![Ortada not; link defteri, konu dizini, bilgi sayfası, okuma kartı ve skill taslağı onu gösterir. Altta Taxonomy ve yedekler](docs/images/vault-tr.png)

OKF'den iki fark var: bağlantılar Obsidian'ın `[[not]]` biçimindedir ve `index.md` de notları bu biçimde listeler.

### İşler ters giderse

Paylaşılan sayfalar güvenilmeyen metindir, yapay zekânın cevabı da yanlış olabilir. Kod ikisini de baştan varsayar.

| Risk | Caroline ne yapar |
|---|---|
| Sayfada yapay zekâya gizli talimat var | Yapay zekâ geçici bir klasörde çalışır, kasa ona verilmez. `claude` ayrıca tüm araçları kapalı çalışır. |
| Sayfada HTML veya betik var | PDF üretilirken HTML ve görseller kapalıdır. |
| Yapay zekâ kötü cevap verdi | Yerleştirme ve kart cevaplarında izinli konular, zorunlu bölümler ve uzunluk denetlenir. Kötü kart bir kez daha denenir, yine olmazsa yazılmaz. |
| Yapay zekâ notu yanlış yere koydu | Not değişmeden veya taşınmadan önce kopyası `.curate/backups` içine alınır. Notlar taşınır, silinmez. |
| Site cevap vermiyor | Link saklanır, en az birer saat arayla en fazla üç kez denenir. |

### Nasıl öğrenir

![Bir notu taşımak Caroline'a örnek olur. Beş veya daha çok not hiçbir konuya uymazsa yapay zekâ konu taslağı yazar; konu ancak notların yüzde 80'i oraya düşer ve eski örneklerin yüzde 90'ı yerinde kalırsa eklenir.](docs/images/learning-tr.png)

- **Konular veridir**, kod değil. Başlangıç listesi `caroline/topics.seed.json`; değiştiği anda kasanda sana ait `Taxonomy/topics.json` oluşur.
- **Haftada en fazla üç konu** eklenir ve her karar `Taxonomy/learning.jsonl` dosyasına yazılır.

### Ne nerede durur

```text
~/Caroline
├─ Inbox/               yeni gelen linkler
├─ Knowledge/<konu>/    yerleşmiş notlar ve her bilgi için tek satırlık _Bilgi.md
├─ Hobbies/<konu>/      aynısı, iş dışındaki her şey için
├─ Reading/Digests/     okuma kartlarının Markdown hali
├─ Skills/Taslak/       skill taslakları
├─ Taxonomy/            konular, örnekler ve karar kaydı
└─ .curate/backups/     değişiklikten önce alınan kopyalar
```

| Şu dosyayı oku | Şunu anla |
|---|---|
| [`pipeline.py`](caroline/pipeline.py) | aşamaların sırası |
| [`phone_links.py`](caroline/phone_links.py) | her link türünün nasıl alındığı |
| [`curate.py`](caroline/curate.py) | yerleştirme, öğrenme ve yeni konular |
| [`reading.py`](caroline/reading.py) | kartlar, bilgi kayıtları ve skill taslakları |
| [`model.py`](caroline/model.py) | yapay zekâyla konuşan tek yer; yeni motor buraya eklenir |

## Ayarlar

| Değişken | Anlamı | Varsayılan |
|---|---|---|
| `BRAIN_STORE_PATH` | Kasa klasörü | `~/Caroline` |
| `CAROLINE_MODEL_CMD` | Kendi yapay zekâ komutun, örneğin `ollama run <model>` | `agy`, yoksa `claude` |
| `CAROLINE_LANG` | Not ve kart dili. `Turkish` dışında bir değer, başlıkları ve dosya adlarını İngilizce yapar | `Turkish` |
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
- Caroline meşgulken gelen link, klasörde bir sonraki değişikliğe kadar bekleyebilir; `caroline run` onu işler.
- Küçük yerel modeller cevap doğrulamasını geçemeyebilir; not bir sonraki çalıştırmayı bekler.
