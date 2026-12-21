"""The words Caroline itself writes: headings, file names and the status page.

The code and the model's answer format use the Turkish words; ``t`` turns one into English when it is written to disk.
Turkish readers keep the Turkish words, every other CAROLINE_LANG gets the English ones.
"""

from __future__ import annotations

from caroline.model import language

EN = {
    # reading card and skill draft
    "Bilgi": "Knowledge", "Skill taslağı": "Skill draft", "Geç": "Skip",
    "Taslak": "Drafts", "_Bilgi.md": "_Facts.md", "kaynak": "source", "Kaynak": "Source", "bilinenler": "what is known",
    "Okunan kaynaklardan otomatik çıkarılır. Her satırın sonunda kaynağı var.": "Collected automatically from what was read. Every line ends with its source.",
    "Taslak: kaynağın iddiası, henüz denenmedi. Gerçek bir işte kullanılıp işe yararsa etkinleşir.": "Draft: this is what the source claims, not tested yet. Try it once before you rely on it.",
    # note
    "## Özet": "## Summary", "**Ana noktalar**": "**Key points**", "**Varlıklar:**": "**Names:**", "**Bu not şu sorulara cevap verir**": "**This note answers**",
    "## Görsellerden okunan metin": "## Text read from images", "## Konuşma metni": "## Spoken text",
    "Slayt": "Slide", "Kare": "Frame",
    "### Alıntılanan tweet": "### Quoted post", "X gönderisi": "X post", "## Gönderi": "## Post", "## Yorumlar": "## Comments", "## Öne çıkan başlıklar": "## Top posts",
    # phone folder
    "Brain Okuma Özetleri": "Brain Reading Cards", "00-Durum.pdf": "00-Status.pdf", "Okunanlar": "Read", "Sorular.txt": "Questions.txt",
    "Brain-Okuma-Ozetleri-OKU-BENI.txt": "READ-ME-FIRST.txt",
    "Ocak": "January", "Şubat": "February", "Mart": "March", "Nisan": "April", "Mayıs": "May", "Haziran": "June",
    "Temmuz": "July", "Ağustos": "August", "Eylül": "September", "Ekim": "October", "Kasım": "November", "Aralık": "December",
    "Okuma kartı": "Reading card", "Durum sayfası": "Status page", "dk": "min", "güncel": "current",
    # status page
    "Durum": "Status", "Konu": "Topic", "Başlık": "Title", "Caroline durumu": "Caroline status", "Okunmayı bekleyen": "Waiting to be read", "okunan": "read",
    "Okudum işareti: PDF'i Dosyalar'da **Okunanlar** klasörüne sürükle. Soru sormak: **Sorular.txt** dosyasına `K012 sorum` yaz.":
        "Done with a card? Drag its PDF into the **Read** folder. Have a question? Write `K012 my question` in **Questions.txt**.",
    "Yeni skill taslakları": "New skill drafts",
    "Kaynaktan çıkan yöntemler. Senin bir şey yapman gerekmez; ilgili bir işte kullanılıp işe yararsa etkinleşir.": "Methods found in your sources. They are not tested: read one and try it before you rely on it.",
    "Yeni taslak yok.": "No new drafts.", "Son gelen linkler ve akıbetleri": "Recent links and what became of them",
    "denemede alınamadı, linki elle aç": "attempts failed, open the link yourself", "içerik alınamadı, yeniden denenecek": "could not be fetched, will be tried again",
    "içerik yakalanamadı (arşivde, sen bakacaksın)": "nothing captured (archived, have a look yourself)", "gürültü (arşivde)": "noise (archived)", "işleniyor": "in progress",
    "okuma notu hazır": "reading card ready", "kayıtlı, okuma notu gerekmedi": "saved, no card needed", "Dikkat": "Needs attention", "Sorun yok.": "Nothing to fix.",
    "Son kürasyon": "Last run", "yeni işlenen": "newly filed", "okuma notu": "reading cards", "Sorduklarına cevaplar": "Answers to your questions",
    # questions
    "# Her satır bir istek. Örnek: K012 Windows'ta çalışır mı?   veya   okudum K012\n": "# One request per line. Example: K012 does it work on Windows?   or   read K012\n",
    "Devam sorusu:": "Next question:", "## Sorular ve cevaplar": "## Questions and answers", "Soru": "Question",
    "Bu kodla bir okuma notu bulunamadı. Kodu 00-Durum.pdf içinden kontrol et.": "No reading card has this code. Check the code in 00-Status.pdf.",
}

# Fixed labels inside the model's answer, longest first where one contains another.
CARD = (
    ("**Karar: Skill taslağı**", "**Decision: Skill draft**"), ("**Karar: Bilgi**", "**Decision: Knowledge**"), ("**Karar: Geç**", "**Decision: Skip**"),
    ("**Süre:** 1 dk", "**Time:** 1 min"), ("**Süre:**", "**Time:**"),
    ("## Nedir?", "## What is it?"), ("## Nasıl çalışır?", "## How does it work?"), ("## Sana ne katar?", "## What is in it for you?"),
    ("**Ne zaman kullanılır:**", "**When to use:**"), ("**Ad:**", "**Name:**"), ("**Adımlar:**", "**Steps:**"), ("Ne zaman:", "When:"),
)


def turkish() -> bool:
    return language().strip().lower() in ("turkish", "türkçe", "tr")


def t(word: str) -> str:
    return word if turkish() else EN[word]


def card(md: str) -> str:
    if not turkish():
        for tr, en in CARD:
            md = md.replace(tr, en)
    return md

