<p align="right"><a href="README.md">English</a> · <b>Türkçe</b></p>

<p><img src="docs/images/hero.svg" alt="BigHead 2ndBrain. Kaynakların girer, bağlantılı ve kaynaklı bir wiki çıkar. Claude Code ve Obsidian için ikinci beyin." width="100%"></p>

**Claude Code + Obsidian** için kişisel bir ikinci beyin. Andrej Karpathy'nin "LLM Wiki"
desenine dayanır: sen değişmez ham kaynakları toplarsın, Claude bunlardan birbirine bağlı bir
wiki derler ve bakımını yapar; kısa bir şema dosyası ikinizi aynı kurallarda tutar.

> **Durum: v0.8, deneysel.** Skill'ler ve vault şeması 0.x sürümleri arasında hâlâ
> değişebilir. Güncellemeler mevcut bir vault'u asla yeniden yazmaz; vault'unun `CLAUDE.md`
> dosyasının ilk satırı hangi şablondan kurulduğunu gösterir. Şimdiye kadar Windows'ta test
> edildi; macOS ve Linux geri bildirimleri memnuniyetle karşılanır.

## Neden

- **Wiki sohbet değil, derlenir.** Bilgi sohbet geçmişinde kaybolmaz; kaynaklı, bağlantılı
  sayfalarda birikir.
- **Tasarımı gereği dürüst.** Her iddia kaynağa bağlanır; kaynaksız, geçici ve tartışmalı
  iddialar işaretlenir; tarihli bilgiler tarihini taşır.
- **Obsidian'la birlikte yaşar.** Düz Markdown, wikilink, bağımlılık yok. Claude notlarını
  yeniden adlandırmaz, Obsidian ayarlarına dokunmaz.
- **Aboneliğe uygun.** Claude Pro/Max için tasarlandı; API key gerekmez.

## Hızlı başlangıç

```
claude plugin marketplace add erayozenn/BigHead-2ndBrain
claude plugin install bighead@bighead
```

Sonra Claude Code'u boş bir klasörde (veya mevcut bir Obsidian vault'unda) aç, `/bighead:init`
çalıştır ve [docs/obsidian-setup.md](docs/obsidian-setup.md) adımlarını izle. Ondan sonra düz
cümlelerle iste: "bu makaleyi ingest et", "wiki'm X hakkında ne diyor", "bunu kaydet". Claude uygun
skill'i kendisi seçer.

Kurulum, güncelleme ve gereksinimlerin tamamı: [Kurulum](#kurulum).

## Nasıl çalışır

<p><img src="docs/images/how-it-works.svg" alt="Nasıl çalışır: ham kaynaklar /ingest ile wiki'ye derlenir, /query wiki'den cevaplar, /save wiki'yi genişletir; oturum hafızasını /handoff korur" width="100%"></p>

```
raw/     senin kaynakların (Claude için salt okunur)
wiki/    Claude'un yazdığı sayfalar: kaynaklar, kavramlar, varlıklar, sentezler
notes/   senin notların (Claude asla düzenlemez)
```

Wiki'deki her sayfa aynı şemaya uyar ve bir hook her sayfayı Claude yazarken kontrol eder:

<p><img src="docs/images/page-anatomy.svg" alt="Bir wiki sayfasının anatomisi: frontmatter, gelecekteki ajan için özet, kaynaklı iddialar, tarihli bilgiler, tartışmalı ve geçici işaretleri" width="100%"></p>

Ayrıntılar: [docs/architecture.md](docs/architecture.md) (İngilizce).

## Neler yapabilirsin

Her skill `/bighead:<ad>` olarak çalışır ya da isteğin uyduğunda kendiliğinden devreye girer.

**Wiki'yi kur**

- **`init`** — Şablonlardan bir vault kurar. Önce deneme çalıştırması; hiçbir dosyanın üzerine yazmaz.
- **`ingest`** — PDF, web sayfası, metin dosyası ya da video transcript'ini `raw/` içine alır, seninle tartışır, kaynaklı wiki sayfaları yazar.
- **`query`** — Okuma bütçesi içinde wiki'den cevap verir, her iddiayı kaynaklar, wiki yetmediğinde söyler.
- **`save`** — İyi bir cevabı ya da karşılaştırmayı sentez sayfası olarak saklar.
- **`lint`** — Wiki'nin sağlık kontrolü: şema, kırık linkler, kopyalar, eskimiş sayfalar, çelişkiler. Yalnızca onayladıklarını düzeltir.

**Ondan öğren**

- **`teach-back`** — Bir konuyu kendi cümlelerinle anlat; eksikler ve hatalar soru olarak döner.
- **`review`** — Obsidian Spaced Repetition formatında bilgi kartları ve sohbette sınav.
- **`exam`** — Sayfalara göre puanlanan deneme sınavı, proje savunması ya da mülakat pratiği.
- **`research-deep`** — Vault'un ötesinde araştırma: önce wiki, sonra web; kaynakları sıralı, atıflı bir rapor.

**Projeleri ve günleri yürüt**

- **`project`** — Her proje için temiz bir oturumun devam edebileceği tek bir hub sayfası, artı standup.
- **`playbook`** — Denenmiş prosedürler; her adımda kanıt, tekrar kullanmadan önce bir hüküm.
- **`challenge`** — Bir karara ya da fikre kendi sayfalarından itirazlarla red-team.
- **`handoff`** — Oturumu kapat: hot cache'i yeniden yaz ki sonraki oturum sıfırdan devam etsin.
- **`today`** / **`weekly`** — Güne başlangıç planı; eskimiş hub'ları işaretleyen haftalık değerlendirme.
- **`career`** — Kanıt linkli wins log, ona göre kontrol edilen CV maddeleri, iş ilanı eşleştirme.

<details>
<summary><b>Tüm skill başvurusu</b>: argümanlar ve her skill'in tam olarak ne yazdığı</summary>

| Skill | Ne yapar |
|---|---|
| `/bighead:init [hedef klasör]` | Şablonlardan bir vault kurar — klasörler, `CLAUDE.md` şeması, hot cache, index, log, ayarlar — boş bir klasörde veya mevcut bir Obsidian vault'unda. Önce deneme çalıştırması yapar; hiçbir dosyanın üzerine yazmaz. |
| `/bighead:ingest <yol-veya-url> [text\|smart\|full]` | Bir kaynağı `raw/` içine alır (PDF, web sayfası, metin dosyası ya da YouTube URL'si, `.vtt`/`.srt` dosyası veya yapıştırılmış metinden video transcript'i; yaklaşık 30 sn'lik zaman damgalı paragraflara temizlenir), uygun maliyetle okur, seninle tartışır, wiki sayfalarını yazar (değer eşiğini geçmeyen kaynak için tek register satırı), index/log/hot cache'i günceller, link ve alıntıları doğrular. |
| `/bighead:query <soru> [quick\|standard\|deep]` | Wiki'den cevap verir — hot cache, index, sonra okuma bütçesi içinde en ilgili sayfalar — her iddiayı kaynaklar, wiki yetmediğinde bunu açıkça söyler. |
| `/bighead:save [başlık veya kaydedilecek şey]` | Oturumdaki iyi bir cevabı veya karşılaştırmayı sentez sayfası olarak kaydeder (veya mevcut birini genişletir); kaynakları ve belirsizlik işaretlerini korur. Kaydetmesini sen istersen wiki dosyalarına hemen yazar ve nasıl geri alınacağını söyler; başka her şey için önce sorar. |
| `/bighead:handoff [sonraki oturum için not]` | Oturum sonu devri: hot cache'in "Now" bölümünü yeniden yazar, kelime sınırında tutar, commit edilmemiş işi bildirir, düzeltmelerinden öğrenilen kuralları önerir. |
| `/bighead:lint [quick\|standard\|deep]` | Wiki'nin sağlık kontrolü: script taraması (şema, kırık linkler, kopyalar, sahipsiz sayfalar, index kapsamı, boyutlar, eskimiş sayfalar) ve okuma bütçesi içinde yargı kontrolleri (çelişkiler, tarihsiz bilgiler, kaynak eksikleri, sayfası olmayan kavramlar). Önce rapor verir; yalnızca onayladıklarını düzeltir. |
| `/bighead:teach-back <konu veya notes/ dosyası>` | Anlayışını sına: bir konuyu kendi cümlelerinle açıklarsın, Claude bunu wiki ile karşılaştırır ve eksikleri, hataları, belirsiz noktaları soru olarak döner. Hiçbir şey yazmaz. |
| `/bighead:review make <sayfa> \| quiz [deste]` | Bilgi kartları: bir wiki sayfasından hatırlama kartları taslağı çıkarır, onayladıklarını `cards/` içine ekler (Obsidian [Spaced Repetition](https://github.com/st3v3nmw/obsidian-spaced-repetition) formatı) ya da sohbette, vadesi gelenlerden başlayarak seni sınar. Mevcut kartlara ve zamanlamalarına asla dokunmaz. |
| `/bighead:exam <sayfa> [n] [one-by-one] \| <proje> defense [n] \| <konu> interview [n] [tr]` | Bir kaynak veya konu sayfasından ve linklediği kavramlardan deneme sınavı: karışık sorular (tanım, hesaplama, neden/ne zaman, karşılaştırma), sayfalara atıflı rubrikle puanlama, zayıf konular ve takip önerileri. `defense` bir projeyi hub'ı ve proje sayfalarından sözlü savunma gibi sorar (neden bu seçim, ne ölçüldü, sonucu ne bozabilir, sırada ne var), her soruya bir takip sorusuyla tek tek; gerekçesi sayfalarda olmayan kararları uydurmaz, listeler. `interview` wiki sayfaları ve hub'lardan İngilizce teknik mülakat soruları sorar (kavram, trade-off, "projeni anlat"). Log satırı dışında hiçbir şey yazmaz. |
| `/bighead:research-deep <soru> [quick\|deep]` | Vault'un ötesinde araştırma: önce wiki, sonra eksikler için arama bütçesi içinde web; kaynakları otoriteye göre sıralanmış, atıflı bir rapor döner. Kendisi bir şey yazmaz — ingest edilecek kaynakları sen seçersin, raporu kaydedebilirsin. |
| `/bighead:career wins [since YYYY-MM-DD] \| cv [rol] [tr] \| match` | Kariyer kanıtı: `wins` hub'larından, status sayfalarından ve log'dan ölçülebilir sonuçları `areas/career/wins.md`'ye taslak olarak çıkarır (tarih, proje, sonuç, önce → sonra, beceriler, kanıt linki); `cv` bir rol için STAR tarzı maddeler yazar, her biri bir wins satırına atıf yapar ve bir script, sayıları atıf yaptığı satırlarda olmayan maddeyi reddeder, satırların desteklemediği güçlü fiilleri ("designed", "led") işaretler ve bunlar kanıt sayfasıyla kontrol edilir; önce rolü sorar; `match` yapıştırdığın iş ilanını vault'la karşılaştırır (gösterilmiş / çalışılmış / eksik) ve eksikleri ingest, araştırma veya flashcard'a yönlendirir. Sayfalar private; yalnızca onayladığını yazar. |
| `/bighead:challenge [<proje> [karar] \| <fikir>]` | Bir karara, plana ya da fikre karşı red-team: öncülleri, kendi hub'larından, derslerinden, playbook'larından ve wiki'nden en güçlü itirazlar (her biri alıntılı ve kaynaklı; genel olanlar "vault'tan değil" diye işaretli), ne doğru olmak zorunda, bir pre-mortem ve önce yapılacak en ucuz kontrolle bir hüküm. Yalnızca bir log satırı yazar; onaylarsan hub'daki karara tarihli bir not eklemeyi önerir. |
| `/bighead:project new <ad> \| open [ad] \| standup [ad] \| update <ad>` | Proje belleği: her proje için temiz bir oturumun kaldığı yerden devam edebileceği tek bir ana sayfa (hedef, repo pointer'ı, güncel durum, sıradaki adım, kararlar, dersler); isteğe bağlı olarak `## People` ve `## Procedures` kontrol listeleri olan bir overview sayfası ve bir durum sayfası. Sıradaki adımlara `📅` teslim tarihi eklenebilir. `open` hiçbir şey yazmaz ve ana sayfanın görmediği repo commit'lerini sayar; değişiklikler ancak sen onaylayınca yazılır. |
| `/bighead:playbook save <slug> \| use [slug] \| record <slug> \| retire <slug>` | Denenmiş prosedürler: bir işi yapmanın tekrar kullanılabilir her yolu için bir sayfa; adımlarda kanıt etiketleri, denendiği bağlamlar ve sürüm geçmişi. `use` önce prosedürü kaynaklarıyla karşılaştırıp bir hüküm verir; yalnızca onayladığın sonuçlar sayılır; bir playbook'u skill'e yükseltmeyi önerebilir ama kararı sen verirsin. Hiçbir şey silinmez. |
| `/bighead:today [odak]` | Güne başlangıç: hot cache, açık thread'ler, son log, bugünkü daily note, vadesi gelen kartlar ve 7 gün içinde dolan proje adımları → kısa bir plan ve bir hatırlama sorusu. Hiçbir şey yazmaz. |
| `/bighead:weekly [YYYY-Www]` | Haftalık değerlendirme: eklenen, değişen ve karar verilen şeyler, eksikler, thread'ler, kartlar, güncelliğini yitirmiş görünen proje hub'ları (eski "As of" tarihi veya görülmemiş repo commit'leri) ve güncelleme önerisi, gelecek hafta için üç öneri; onaylarsan `archive/` içine kaydedilir. |

İsteğin uyduğunda Claude bu skill'leri kendiliğinden de kullanır (ör. "bu makaleyi ingest et").

**Lint sınırı.** Birden çok satıra yayılan code span ve blockquote içindeki fence düz metin sayılır;
bu yüzden içlerindeki bir link kırık olarak raporlanabilir.

**Veri klasörleri.** Wiki olmayan veri klasörüne, örneğin `areas/` altındaki eval çıktılarına, boş
bir `.lint-skip` dosyası koy: lint o klasörün sayfalarını atlar (link hedefi olmaya ve aynı ad
kontrolüne girmeye devam ederler) ve klasörü raporunda adıyla belirtir. Vault kökünde ve `wiki/`
altında dikkate alınmaz. Yazma anındaki validator bu dosyayı okumaz.

</details>

**Çalışma modu.** Plugin ayrıca bir `tutor` [output style](https://code.claude.com/docs/en/output-styles)
içerir: çalışma sorularında Claude önce senin tahminini ister, ipuçlarını kademeli verir, tam
cevabı yalnızca sen istediğinde gösterir; vault işlemleri (ingest, lint, …) her zamanki gibi
çalışır. `/output-style bighead:tutor` ile açılır, `/output-style default` ile kapanır.
Varsayılan olarak asla açık değildir. Ingest de makale veya ders kaynaklarında, okumadan önce
2–5 sorunu almayı bir kez (atlanabilir) teklif eder ve bunları kaynak sayfasında cevaplar.

> **Bir skill'i mi düzenledin?** Ardından `/reload-plugins` çalıştır — yoksa mevcut oturumda eski
> metin çalışmaya devam eder.

## Kod repolarından kullanım

Claude Code'u genelde vault'ta değil, bir kod reposunda açarsın. Plugin'i vault'una yönlendirince
aynı hafıza seninle oraya gelir: oturum başında kısa bir not, projenin hub sayfası ve push öncesi
bir kontrol listesi.

<p><img src="docs/images/projects.svg" alt="Kod reposundan kullanım: oturum başında not, vault'taki proje hub'ı ve oturumdaki ilk git push'ta kontrol listesi" width="100%"></p>

**Ayarla.** Plugin'in **Vault folder** seçeneğine vault'unun klasörünü yaz: oturumda
`/plugin configure bighead@bighead`, ya da `claude plugin install bighead@bighead --config vault_path=<vault klasörü>`. Boş bırakırsan kit yalnızca vault içinde çalışır. Claude Code başladığın klasörün
dışındaki okumaları engelleyebileceği için vault'u kullanıcı ayarlarına da ekle
(`"permissions": {"additionalDirectories": ["<vault klasörü>"]}`) ya da oturumu
`claude --add-dir <vault klasörü>` ile başlat.

- **project, save, handoff, playbook, query, ingest, research-deep, exam, career ve challenge** orada çalışır; diğer
  skill'ler yalnızca vault içinde çalışır.
- **"Bunu kaydet"** slash komut olmadan çalışır: proje kararları hub'a (değişikliği onaylayınca),
  genel bilgi wiki'ye gider; sonraki proje onu oradan bulabilir.
- **Koruma:** `wiki/`, `cards/`, `index.md`, `log.md` ve `hot.md`'ye yazma doğrudan geçer; vault'taki
  diğer her yol, accept-edits modunda bile önce sorar. Vault'a yönelik shell silme ve taşıma
  komutları reddedilir.

<details>
<summary><b>Oturum notu ve kontrol listesi</b> ayrıntılı</summary>

- **Oturum başında kısa bir not** (yaklaşık 500 token) gelir: vault'un yeri, `**Repo.**` yolu bu
  klasörü içeren (ya da isteğe bağlı `**Remote.**` satırı reponun remote'uyla eşleşen) proje
  hub'ı ve vault dışından çalışma kuralları: yapmadan önce araştır, hub değişikliğini yazmadan önce
  göster, tarihli wiki bilgilerini kontrol et, hub'ı ve kendi klasöründe linklediği sayfaları oku
  ama istenmedikçe başka projeye bakma, vault
  içeriğini repoya, commit'lere ya da PR'lara koyma. Birden çok hub eşleşirse Claude sorar; hiçbiri
  eşleşmezse hub adı vermez. Tek hub eşleşince tarihi geçmiş ya da 7 gün içinde dolan sıradaki
  adımları da gösterir (`📅 YYYY-MM-DD`, Obsidian Tasks biçimi) ve projenin `## People` ile
  `## Procedures` bölümlerini işaret eder; böylece "PR öncesi" gibi listeler doğru anda okunur.
- **Kontrol listesi:** Claude bir oturumda ilk kez `git push`, `gh pr create` ya da `gh pr merge`
  çalıştırdığında bir hook o tek çağrıyı durdurur ve projenin `## Procedures` bölümündeki uygun
  `### Before ...` listesini gösterir (push için yoksa "Before a PR"; merge için "Before a merge" ya
  da "Before a release"). Claude her maddeyi kontrol eder, yapılmamış madde varsa sana sorar ve
  komutu her maddeye cevap veren bir yorum satırı ekleyerek tekrar çalıştırır, örneğin
  `# bighead-checklist: 1 done; 2 n/a: CSS değişmedi; 3 user ok: ekran görüntüsüz push`.
  Hook girişleri sayar (`;` girişleri ayırır): satır yoksa, sayı yanlışsa ya da çıplak `not done`
  varsa reddeder. Bir giriş parantez içinde kısa bir not taşıyabilir, örneğin
  `1 done (testler geçti; lint temiz)`; `;` yalnızca bu notun içinde geçebilir. Reddedilen çağrının
  hiçbir parçası çalışmaz, bu yüzden ret metni komutun tamamını yeniden ister. Satır
  geçerli olunca o komut türü oturumun geri kalanında geçer; liste yoksa durdurmaz. Cevabın
  biçimini kontrol eder, doğruluğunu değil.

Gerçek bir vault'un kopyası, iki repo ve hub'ı olmayan bir klasörle kabul testinden geçti; sonuçları
çalıştırmadan önce dondurulmuş bir spec'e göre kör bir değerlendirici puanladı: hafıza 14/14 bilgi
ve uydurma yok, yapmadan önce araştırma, slash komutsuz kaydetme, bir projede kaydedilen bilginin
diğerinden bulunması (bir ipucundan sonra), tarihli wiki bilgisinin PyPI'dan kontrolü, commit'lerde
vault metni yok, shell silmeleri engelli. İlk çalıştırma beş senaryoda kaldı, çünkü proje
oturumları vault'un `CLAUDE.md` dosyasını hiç yüklemiyor; artık oturum notu bu kuralları taşıyor.
Tek vault, tek model, yalnızca Windows.

</details>

<details>
<summary><b>Standup, kullanım raporu ve oturum kayıtları</b></summary>

**Standup.** "Bu projede bugün ne yapmalıyım" dediğinde (ya da standup istediğinde) Claude
`project standup` çalıştırır: hub'daki tarihli adımlar, People bölümü, hub güncellendiğinden beri
gelen commit'ler ve hub'daki `**Remote.**` üzerinde salt okunur `gh` sorguları (açık PR'ların ve
her birinin neyi beklediği, senden istenen incelemeler, sana atanan issue'lar ve milestone
tarihleri) birleşip bugün yapılacak en fazla üç iş ve kimin kimi beklediği listesine dönüşür.
GitHub CLI'de oturum açık olmalı; ağa sadece istendiğinde çıkar ve hiçbir şey göndermez. Takım
arkadaşlarına mesajları senin göndermen için taslak olarak yazar.

**Hub gerçek işte kullanılıyor mu?** Kit klasöründe `python skills/project/scripts/usage_report.py --human`
Claude Code oturum kayıtlarını okur ve notunda hub adı geçen oturumlar için sayar: hub okundu mu,
proje dosyaları düzenlendi mi, hub güncellendi mi ve proje dosyaları kaç kez hub güncellenmeden
değişti; ayrıca kaç kontrol listesi hatırlatması gösterildiğini ve hatırlatılan komutların kaçının
tekrar çalıştırıldığını sayar. Yalnızca okur, model çağırmaz, hiçbir şey yazmaz ve `--names` eklemedikçe proje adı
vermez. Varsayılan aralık 14 gün (`--days 0` hepsi); `--since YYYY-AA-GG` yalnızca o günden
sonraki hatırlatmaları sayar (bir değişiklikten sonra ölçmek için). Devam ettirilen bir oturumun
kaydında tekrarlanan hatırlatma bir kez sayılır. Kayıt biçimi belgelenmemiş olduğu için
sayıları kanıt değil, işaret olarak al.

**Oturum kayıtlarını sakla.** Claude Code 30 günden eski oturum kayıtlarını varsayılan olarak siler
([belge](https://code.claude.com/docs/en/claude-directory)). Daha geriye bakmak ya da ölçmek için
`~/.claude/settings.json` içinde `"cleanupPeriodDays"` değerini yükselt (örneğin `365`).

</details>

## Güvenlik önlemleri

Dört hook vault'u dürüst ve zor bozulur tutar. Python'un standart kütüphanesiyle çalışırlar.

| Hook | Ne zaman | Ne yapar |
|---|---|---|
| **Guard** | yazma, düzenleme ya da shell komutundan önce | `raw/`'ı, `author: me` notlarını ve `.obsidian/`'ı korur; vault'ta shell silme ve taşımayı reddeder. |
| **Validator** | yazma ya da düzenlemeden sonra | Sayfayı şemaya göre kontrol eder; sorunlar düzeltmesi için doğrudan Claude'a döner. |
| **Oturum başlangıcı** | oturum açılınca | Bir kod reposundan çalışırken kısa notu ekler. |
| **Kontrol listesi** | ilk `git push`, `gh pr create` ya da `gh pr merge` | Projenin kontrol listesini gösterir ve her madde için cevap ister. |

<details>
<summary><b>Her hook neyi kontrol eder, sınırları neler</b></summary>

**Guard.** Plugin, bir vault içinde (`raw/` klasörü ve `# Vault Schema & Rules` ile başlayan bir `CLAUDE.md`
olan klasör) her `Write`, `Edit` ve `NotebookEdit` öncesinde çalışan bir `PreToolUse` hook'u içerir.
Şunları reddeder:

- `raw/` altındaki mevcut dosyalarda değişiklik ve `raw/web/` dışında yeni raw dosyası
- frontmatter'ında `author: me` olan notlarda düzenleme
- herhangi bir `.obsidian/` klasörünün altındaki her şey

Vault dışında hiçbir şey yapmaz. Guard vault içinde kendisi hata verirse, düzenlemeyi geçirmek
yerine engeller. Vault dışında açılmış bir oturumda ("Kod repolarından kullanım"),
`wiki/`, `cards/`, `index.md`, `log.md` ve `hot.md` dışındaki her vault yolu önce sorar.

**Shell komutları.** Guard `Bash` ve `PowerShell` komutlarını da okur. Vault'u (ya da **Vault
folder** seçeneğini) adlandıran silme, taşıma ve `>` yönlendirmelerini, ve vault içinde
çalıştırılan böyle her komutu (`git rm`, `git mv`, `git clean`, `git reset --hard` dahil) reddeder.
Her shell komutuna yaklaşık 0,2 sn ekler.

**Sınırlar:** shell kontrolü bir ayrıştırıcı değil, metin sezgisidir. Değişkenler, glob'lar, vault
dışından göreli yollar ve dolaylı silmeler (`python -c "os.remove(...)"`) görülmez; kalanını git
geri alınabilir kılar. Metni shell sırasıyla okur: tırnak içi metin, yorumlar, PowerShell
here-string'leri ve heredoc gövdeleri (heredoc bir shell'e verilmiyorsa; `bash <<EOF` ya da
`cat <<EOF | sh` verilir) komut sayılmaz, bu yüzden tırnak içindeki kod (`bash -c 'rm x'`) da
görülmez. Geri kalan metinde fiil nerede olursa olsun sayılır; bu yüzden vault içinde zararsız
bir `echo rm` ya da `grep -r rm .` da reddedilir, bir guard için güvenli taraf. `raw/` dışında oluşturulmuş, bir raw dosyasına giden hard link sıradan bir dosya gibi
görünür, bu yüzden korunmaz.

**Oturum başlangıcı.** Bir `SessionStart` hook'u "Kod repolarından kullanım" bölümündeki
kısa notu ekler. **Vault folder** boşsa, vault içinde ya da herhangi bir hatada sessiz kalır.

**Kontrol listesi.** Proje oturumunda `git push`, `gh pr create` ve `gh pr merge` üzerinde çalışan
bir `PreToolUse` hook'u, oturum ve tür başına ilk çağrıyı bir kez reddeder; gerekçe, projenin
overview sayfasındaki uygun kontrol listesidir. Düz bir bağlam notu Claude'a ancak komut çalıştıktan
sonra ulaşırdı. Tekrar çalıştırılan komut, her üst düzey liste maddesi için bir giriş içeren bir
`# bighead-checklist:` yorum satırı taşımalıdır (`done`, `n/a: <neden>` ya da `user ok: <kullanıcının
izin verdiği şey>`); gerçek kullanımda yalnızca ret metni, 7 hatırlatmanın hiçbirinde madde madde
cevap almadı. Tırnak içindeki metin, yorumlar ve heredoc gövdeleri (heredoc bir shell'e
verilmiyorsa) komut olarak okunmaz. Vault içinde, vault'ta çalışan bir push ya da PR için
(`git -C <vault>`, öncesinde `cd <vault>`), tek bir hub eşleşmediğinde, liste olmadığında ve kendi hatasında sessiz
kalır; durumu, eklentinin veri klasöründe oturum ve tür başına küçük bir dosyadır ve 7 gün sonra
silinir.

**Validator.** Bir `PostToolUse` hook'u, Claude'un az önce yazdığı veya düzenlediği her vault
sayfasını şemaya göre kontrol eder: zorunlu frontmatter alanları ve izin verilen değerler, geçerli
tarihler (`updated`, `created`'dan önce ya da gelecekte olamaz), "For future agent" özet callout'u,
geçmiş bir "Goes stale" ayı, BOM/CRLF. Sorunlar doğrudan Claude'a döner ve Claude sayfayı aynı turda
düzeltir. `raw/`, `notes/`, sistem dosyaları ve `author: me` notları atlanır. Validator kendi
hatalarında hiçbir şeyi engellemez.

Python 3 bulunamazsa guard ve validator bir uyarı yazar ve devre dışı kalır; oturum başlangıcı
hook'u sessiz kalır.

</details>

## Arama gerekiyor mu?

Yazarın kendi wiki'sinde henüz değil. `/bighead:query` sayfaları arama motoru olmadan, `index.md`'yi
okuyarak bulur. Çoğu Türkçe soru ve İngilizce sayfalardan oluşan 31 sayfalık bir wiki'de iki test
grep'i, BM25'i, Türkçe normalizasyonlu BM25'i, yalnızca index'i okuyan bir ajanı ve soruyu BM25 için
yeniden yazan bir ajanı karşılaştırdı. Arama kodundan önce commit'lenen kural: Yeniden yazma yöntemi
index ajanından en az 3 soru fazla bulursa arama bağlanır. Bulamadı: İlk testte ikisi de 22 sorunun
22'sini, ikinci testte, soruları index'te görünmeyen sayfa ayrıntılarından gelen 15 sorunun 15'ini
buldu. Script'ler tek başına 22 sorunun 8 ile 13'ünü buldu. Bu yüzden arama bağlı değil; script'ler
kendi vault'unu ölçebilmen için kit'te geliyor ([docs/architecture.md](docs/architecture.md) içinde
"Measuring page finding"). Sınırlar: tek ve küçük bir wiki, yalnızca sayfa bulma, toplam 37 soru.

<p><img src="docs/images/answer-test.svg" alt="Cevap testi, 28 bilgi sorusu: ham kaynaklar üzerinde grep 26, ham parçalar üzerinde BM25 23, /bighead:query 22, yalnızca wiki sayfaları 20" width="100%"></p>

Aynı vault'ta (15 kaynak, 28 bilgi sorusu) daha sonraki bir cevap testi, yöntemlerin yalnızca sayfa
bulmayı değil, cevaplamayı ne kadar iyi yaptığını ölçtü: ham kaynaklar üzerinde grep 26,
ham parçalar üzerinde BM25 23, `/bighead:query` 22, yalnızca wiki sayfaları 20 soruyu doğru
cevapladı; token maliyetleri benzerdi (soru başına grep ~11,6k, query ~10,2k). Hiçbir yöntem cevap
uydurmadı; wiki ayrıntıları sıkıştırırken kaybetti. `/bighead:query` wiki'nin yetmediğini fark
edince ham kaynaklara döner; bu, kaybolan ayrıntının bir kısmını geri kazandırır, hepsini değil.
Tek ve küçük bir derlem; bunu bir benchmark değil, bir ipucu olarak oku.

## Kurulum

Terminalde:

```
claude plugin marketplace add erayozenn/BigHead-2ndBrain
claude plugin install bighead@bighead
claude plugin list        # bighead@bighead  Status: ✔ enabled
```

Ya da bir Claude Code oturumunda: `/plugin marketplace add erayozenn/BigHead-2ndBrain`, ardından
`/plugin install bighead@bighead` — bu, plugin'in panelini açar; kurulumu orada
onaylarsın. Sonra yeni bir oturum başlat (veya `/reload-plugins` çalıştır).

Ardından boş bir klasörde (veya mevcut bir Obsidian vault'unda) `/bighead:init` çalıştır ve [docs/obsidian-setup.md](docs/obsidian-setup.md)
adımlarını izle.

### Gereksinimler

- Claude Code (Pro veya Max abonelik)
- Obsidian
- Git
- Python 3.10+ (hook'lar ve skill script'leri için)
- Windows: Git for Windows (Git Bash) — hook'lar bash üzerinden çalışır. Yoksa Claude Code onları
  PowerShell'de çalıştırır; orada başarısız olabilir ve Write/Edit çağrıları engellenebilir
- İsteğe bağlı: pypdf (`pip install pypdf`), 10 sayfadan uzun PDF'ler ve ucuz salt-metin okuma
  için. Kurulu değilse `ingest` 10 sayfaya kadar olan PDF'leri doğrudan okur.
- İsteğe bağlı: YouTube transcript'leri için [yt-dlp](https://github.com/yt-dlp/yt-dlp) (yalnızca
  altyazı, ses yok). YouTube indirmeleri bir JavaScript runtime ister; yt-dlp
  [Deno](https://deno.com) öneriyor. YouTube'daki değişiklikler indirmeyi her an bozabilir.
  yt-dlp yoksa `ingest` bir `.vtt`/`.srt` dosyası ya da yapıştırılmış transcript alır (YouTube'da
  "Transkripti göster" paneli).

### Güncelleme

Bu marketplace için otomatik güncelleme varsayılan olarak kapalıdır, bu yüzden elle güncelle:

```
claude plugin update bighead@bighead
```

Sonra yeni bir oturum başlat (veya `/reload-plugins` çalıştır). Otomatik güncelleme için `/plugin`
panelini aç, **Marketplaces** sekmesinde `bighead`'i seç ve **Enable auto-update**'i seç. Vault'un
değişmez.

0.8.0'dan itibaren vault'un `.claude/settings.json` dosyası her yol kuralını iki kez listeler:
`/raw/**` (vault köküne bağlı) ve `./raw/**` (o anki klasör). Böylece Claude `cd wiki` çalıştırsa
da kurallar geçerli kalır. 0.8.0'dan önce kurulmuş bir vault eski dosyasını korur: `/` ile başlayan
satırları `templates/vault/claude-settings.json.tmpl` dosyasından `deny` ve `ask` listelerine elle
kopyala.

## Teşekkür

- Andrej Karpathy — [LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
  fikri: ham kaynaklar, LLM'in sürdürdüğü bir wiki ve bir şema dosyası; ingest, query ve lint.
- AgriciDaniel'in [claude-obsidian](https://github.com/AgriciDaniel/claude-obsidian) projesi
  (MIT) — index'ten önce okunan oturum hot cache'i, taslak döndüren salt-okur yardımcılar ve zayıf
  ya da çelişen kanıtı görünür tutma fikirleri.
- Julia Evans — [Get your work recognized: write a brag document](https://jvns.ca/blog/brag-documents/)
  (2019): `career` wins log'unun arkasındaki fikir.
- eugeniughelbur'un [obsidian-second-brain](https://github.com/eugeniughelbur/obsidian-second-brain)
  projesi (MIT) — kişinin kendi vault geçmişine karşı bir iddiayı red-team eden challenge komutu ve
  eskiyen notlar için check-in fikirleri (`challenge`, `/weekly` hub kontrolü).
- Gary Klein — "Performing a Project Premortem" (Harvard Business Review, 2007): `challenge`
  içindeki pre-mortem adımının arkasındaki fikir.

Yalnızca fikirler: hiçbirinden kod veya metin kopyalanmadı; buradaki kurallar ve script'ler
sıfırdan yazıldı.

Fontlar: README şekilleri [Newsreader](https://github.com/productiontype/Newsreader) ve
[IBM Plex Mono](https://github.com/IBM/plex) fontlarının alt kümelerini gömer; ikisi de SIL Open Font
License 1.1 altındadır.

## Lisans

[MIT](LICENSE)
