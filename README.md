# videotrans

`videotrans` teeb video- või helifailist **subtiitrid** (SRT/VTT), **transkriptsiooni** (Markdown/tekst) ning **kokkuvõtte ja peatükid**. Kõnetuvastus käib täielikult sinu arvutis, internetti on vaja ainult kokkuvõtte ja valikulise video-analüüsi jaoks.

Plaanitud ja arutlusel olevad uued funktsioonid on failis [ROADMAP.md](ROADMAP.md).

---

## Kiirstart: rakendus (soovitatav)

Kõige lihtsam on kasutada valmis rakendust. Sinna on ffmpeg ja whisper.cpp juba sisse pandud, Homebrew'd, Pythonit ega terminali pole vaja.

| | Fail | Nõuded |
|---|---|---|
| macOS | `Videotrans-<versioon>-macOS-arm64.dmg` | Apple Silicon (M1 või uuem), macOS 13+ |
| Windows | `Videotrans-Setup-<versioon>-Windows-x64.exe` | Windows 10 (22H2) või 11, 64-bitine |

**Allalaadimine:** <https://github.com/jubejuss/videotrans/releases/latest> – lehe allosas **Assets** on `.dmg` (macOS) ja `.exe` (Windows). GitHubi kontot pole vaja.

1. **Paigalda.**
   - macOS: ava DMG ja lohista **Videotrans** kausta **Applications**.
   - Windows: käivita paigaldaja. Administraatori õigusi pole vaja.
2. **Esimene avamine.** Rakendus ei ole Apple'i ega Microsofti juures allkirjastatud (selleks on vaja tasulist arendajakontot), seega süsteem hoiatab:
   - macOS: topeltklõps → hoiatusaknas **Valmis**. Siis  → **Süsteemiseaded → Privaatsus ja turvalisus**, keri alla ja vajuta **Ava ikkagi** (Open Anyway), sisesta parool ja ava rakendus uuesti. Kui macOS ütleb „kahjustatud“ (damaged), käivita Terminalis `xattr -dr com.apple.quarantine /Applications/Videotrans.app`.
   - Windows: sinises SmartScreeni aknas **Rohkem teavet → Käivita ikkagi**.

   Seda on vaja teha ainult üks kord.
3. **Mudelid.** Esimesel käivitusel pakub rakendus mudelid alla laadida (~2,2 GB; eesti keel, vaikuse tuvastus ning muud keeled ja automaatne keeletuvastus). Allalaadimist näeb edenemisribal; katkenud allalaadimine jätkub sealt, kus pooleli jäi. NVIDIA videokaardiga Windowsis pakutakse lisaks CUDA kiirendust.
4. **Claude või ChatGPT** (valikuline, kokkuvõtte ja video-analüüsi jaoks). Vali valikute all **Keelemudel**: Claude (Claude Code) või ChatGPT (OpenAI Codex). Rakendus näitab real **Claude** / **ChatGPT**, kas valitud tööriist on paigaldatud ja sisse logitud. Nupp **Paigalda ja logi sisse…** avab akna, kus
   - **Paigalda** laadib Claude Code'i või Codexi alla ja paigaldab selle sinu kasutajakausta (terminali pole vaja; Claude Code vajab Windowsis enne [Git for Windowsit](https://git-scm.com/download/win), rakendus juhatab sinna);
   - **Logi sisse** avab brauseris sisselogimise. Claude'i puhul vali konto tüüp: Claude'i tellimus (Pro, Max), Team/Enterprise (ettevõtte SSO) või Anthropic Console (API arveldus). ChatGPT puhul logid sisse oma ChatGPT kontoga; kui brauseri tagasisuunamine ei tööta, vali „seadmekoodiga“. Kui brauser näitab pärast sisselogimist koodi, kleebi see aknas olevasse välja;
   - **Logi välja** on jagatud arvuti jaoks.

   Ilma keelemudelita teeb rakendus ikkagi subtiitrid ja transkriptsiooni.
5. **Kasuta.** Lohista video aknasse (või macOS-is Docki ikoonile, Windowsis töölaua ikoonile või paremklõps → **Saada → Videotrans**), vali keel ja valikud ning vajuta **Alusta**. Edenemine on näha ribal; valmis failid ilmuvad loetellu (topeltklõps avab) ja **Ava kaust** näitab neid Finderis / Exploreris.

Valikud aknas:

| Valik | Mida teeb | Käsureal |
|---|---|---|
| Keel | Automaatne (soovitatav) või kindel keel | `-l` |
| Kokkuvõte ja peatükid | vajab Claude Code'i või Codexi (ChatGPT) | `--no-summary` välja |
| Keelemudel | Claude (Claude Code) või ChatGPT (OpenAI Codex) kokkuvõtte ja video-analüüsi jaoks | `--provider claude` / `--provider chatgpt` |
| Loe ka ekraanil olevat teksti | video-analüüs, vt [4C](#c-video-analüüs-valikuline) | `--vision` |
| Video tüüp: ekraanisalvestus, slaidid, demo | video-analüüs vaatab kõiki kaadreid ja märkab väiksemaid muutusi (aeglasem) | `--screen-recording` |
| Tulemused | video kõrvale või valitud kausta | `-o` |

Rakendus kasutab sama seadistust (`~/.config/videotrans/config.toml`), mudelikausta ja vahemälu kui käsureatööriist, nii et mõlemat saab kasutada korraga. Rakenduse sees on ka käsureatööriist: macOS-is `/Applications/Videotrans.app/Contents/MacOS/videotrans-cli`, Windowsis `%LOCALAPPDATA%\Programs\Videotrans\videotrans-cli.exe`.

Inteli Maci jaoks rakendust pole: kasuta [käsurea paigaldust](#3a-macos).

Allpool on kirjas käsurea paigaldus ja kõik üksikasjad.

---

## 1. Mida see teeb

1. Eraldab videost heli (16 kHz mono WAV). Kui fail on OneDrive'is või iCloudis ainult pilves, laaditakse see enne alla.
2. Tuvastab keele, kui seda pole ette antud. Selleks kuulatakse nelja 30-sekundilist lõiku salvestuse eri kohtadest (mitte ainult algust), nii et koosolek, mis algab mõne ingliskeelse sõnaga, tuvastatakse ikkagi eestikeelsena. Kokkuvõte kirjutatakse samas keeles, milles transkriptsioon on.
3. Tuvastab kõne whisper.cpp-ga:
   - eesti keele puhul TalTechi mudeliga `TalTechNLP/whisper-large-v3-turbo-et-verbatim-2604`;
   - muude keelte puhul üldise mudeliga Whisper large-v3-turbo;
   - Silero VAD jätab vaikuse ja taustamüra vahele, nii et mudel mõtleb vähem teksti juurde.
4. Puhastab tulemuse: eemaldab kordustsüklid (sama fraas vähemalt 3 korda järjest), mürasõnad ja kokku kuhjunud ajatemplid.
5. Teeb subtiitrid. Ühes subtiitris on kuni 2 rida, rea kohta kuni 42 märki ja kestus kuni 7 sekundit. Tekst murtakse eelistatult lause või koma järelt.
6. Koostab `claude -p` (Claude Code) või `codex exec` (ChatGPT) abil kokkuvõtte ja peatükid YouTube'i vormingus. Iga peatüki juurde kirjutatakse 1–3 lauset selle sisust. Kui see ebaõnnestub, tehakse kõik muu ikkagi ära.
7. **Valikuline video-analüüs** (vaikimisi väljas, vt [4C](#c-video-analüüs-valikuline)): Claude või ChatGPT vaatab videost võetud kaadreid ja parandab transkriptsioonis valesti kuuldud nimed, terminid ja numbrid, mis on ekraanil kirjas. Parandused jõuavad subtiitritesse, teksti ja kokkuvõttesse.

Kiirus: 1,5-tunnise salvestuse kõnetuvastus võtab M1 Macil umbes 5 minutit. Windowsis sõltub kiirus videokaardist: NVIDIA kaardiga (CUDA) on see sama suurusjärk, ainult protsessoriga mitu korda aeglasem.

Töötab **macOS-is** ja **Windows 10/11-s** (Linuxis käsureal samuti). Paigaldus on erinev, kasutamine sama.

---

## 2. Nõuded

### Arvuti

| | macOS | Windows |
|---|---|---|
| Süsteem | macOS 13 või uuem | Windows 10 (22H2) või 11, 64-bitine |
| Protsessor | Apple Silicon (M1 või uuem) soovitatav; Inteli Mac töötab, aga aeglasemalt | x64 |
| Videokaart | Apple Silicon kasutab Metalit automaatselt | **NVIDIA** (CUDA 12, uus draiver) teeb kõnetuvastuse mitu korda kiiremaks; ilma selleta töötab protsessoril |
| Mälu (RAM) | vähemalt 8 GB, soovitatav 16 GB | vähemalt 8 GB, soovitatav 16 GB |
| Kettaruum | ~2,5 GB (vt allpool) | ~3 GB (vt allpool) |
| Internet | paigaldamiseks; hiljem ainult kokkuvõtte ja video-analüüsi jaoks | sama |

### Tarkvara

Paigaldusskriptid panevad suurema osa ise paika. Täpsemalt on see kirjas iga süsteemi paigaldusjuhendis allpool.

| Tarkvara | Milleks | macOS | Windows |
|---|---|---|---|
| Homebrew | macOS-is tarkvara paigaldamiseks | **käsitsi** (vt [3A](#3a-macos)) | ei ole vaja (kasutatakse wingetit) |
| Python 3.11+ | tööriist ise | `install.sh` paigaldab | `install.ps1` paigaldab |
| ffmpeg | heli ja kaadrite eraldamine videost | `install.sh` paigaldab | `install.ps1` paigaldab |
| whisper.cpp (`whisper-cli`) | kõnetuvastus | `install.sh` paigaldab | `install.ps1` laadib alla |
| Git | koodi allalaadimine ja uuendamine; Windowsis vajab seda ka Claude Code | **käsitsi**: Xcode'i käsureatööriistad (`xcode-select --install`) | `winget install -e --id Git.Git` |
| Claude Code (`claude`) | **valikuline**: kokkuvõte, peatükid ja video-analüüs | vt [Claude Code](#claude-code-valikuline) | vt [Claude Code](#claude-code-valikuline) |
| või Codex (`codex`, ChatGPT) | **valikuline**: sama, Claude'i asemel | vt [ChatGPT](#chatgpt-codex-valikuline) | vt [ChatGPT](#chatgpt-codex-valikuline) |

### Mudelid ja kettaruum

| Fail | Suurus | Milleks | Kohustuslik |
|---|---|---|---|
| `taltech-et-verbatim-ggml.bin` | ~1,6 GB | eesti keele kõnetuvastus (TalTech) | jah |
| `ggml-silero-v6.2.0.bin` | ~1 MB | vaikuse ja müra vahelejätmine (VAD) | soovitatav |
| `ggml-large-v3-turbo-q5_0.bin` | ~550 MB | muud keeled ja automaatne keele tuvastus | ainult `--multilang` / `-MultiLang` korral |
| whisper.cpp Windowsi versioon | CPU ~10 MB, CUDA kuni ~1 GB | kõnetuvastusprogramm | ainult Windowsis |

Lisaks on töö ajal vaja ajutist ruumi: helifail võtab umbes 115 MB iga salvestustunni kohta ja kustutatakse pärast töötlust. Video-analüüsi kaadrid on mõni MB. Vahemällu jäävad ainult väikesed JSON-failid.

> Ilma üldise mudelita (`--multilang`) eeldab tööriist, et kõik failid on eesti keeles. Kui töötled ka inglis- või muukeelseid salvestusi, paigalda see kindlasti.

### Claude Code (valikuline)

Kokkuvõte, peatükid ja video-analüüs tehakse käsuga `claude -p` ehk [Claude Code](https://code.claude.com/docs/en/overview)'iga. Ilma selleta saad subtiitrid ja transkriptsiooni, aga mitte kokkuvõtet (kasuta siis `--no-summary`).

Vaja on:
- Claude'i kontot, millega Claude Code töötab: tasuline **Pro**, **Max**, **Team** või **Enterprise** plaan või Anthropic Console'i API-konto. Tasuta kontoga Claude Code ei tööta.
- Claude Code paigaldust ja sisselogimist:
  ```bash
  # macOS
  curl -fsSL https://claude.ai/install.sh | bash
  ```
  ```powershell
  # Windows (PowerShell); enne seda paigalda Git: winget install -e --id Git.Git
  irm https://claude.ai/install.ps1 | iex
  ```
  Seejärel käivita terminalis `claude`, logi brauseris sisse ja sulge see (`/exit`). Kontrolli: `claude -p "tere"` peab vastama.

Iga fail kulutab kokkuvõtte jaoks ühe Claude'i päringu ja video-analüüsi korral veel ühe. Need lähevad sinu Claude'i plaani kasutuslimiidi või API-arve alla.

### ChatGPT (Codex, valikuline)

Claude'i asemel võib kokkuvõtte, peatükid ja video-analüüsi teha ChatGPT. Selleks kasutatakse [OpenAI Codex CLI](https://developers.openai.com/codex/cli)-d (`codex exec`), millesse logitakse sisse ChatGPT kontoga, nii et API võtit pole vaja.

Vaja on:
- ChatGPT kontot, mille plaan sisaldab Codexit (**Plus**, **Pro**, **Business**, **Edu** või **Enterprise**), või OpenAI API võtit.
- Codexi paigaldust ja sisselogimist (rakenduses teeb seda nupp **Paigalda ja logi sisse…**):
  ```bash
  # macOS
  curl -fsSL https://chatgpt.com/codex/install.sh | sh
  codex login                      # avab brauseris ChatGPT sisselogimise
  ```
  ```powershell
  # Windows (PowerShell)
  irm https://chatgpt.com/codex/install.ps1 | iex
  codex login
  ```
  API võtmega: `printenv OPENAI_API_KEY | codex login --with-api-key`. Kontrolli: `codex login status`.
- Vali pakkuja: rakenduses **Keelemudel → ChatGPT**, käsureal `--provider chatgpt` või seadetes `provider = "chatgpt"`.

Codex käivitatakse ainult lugemisõigusega liivakastis ja sinu `~/.codex/config.toml` seadeid (MCP-serverid, hookid, mudelivalik) ei kasutata. Päringud lähevad sinu ChatGPT plaani kasutuslimiidi või API-arve alla.

### Andmed ja privaatsus

- **Kõnetuvastus toimub täielikult sinu arvutis.** Heli ega videot kuhugi ei saadeta.
- **Kokkuvõtte** jaoks saadetakse valitud keelemudelile (Claude või ChatGPT) transkriptsiooni tekst.
- **Video-analüüsi** (`--vision`) korral saadetakse sellele lisaks videost võetud vähendatud kaadrid (kuni 70 JPEG-pilti).
- Kui salvestus on konfidentsiaalne ja ei tohi organisatsioonist väljuda, kasuta `--no-summary` või lülita kokkuvõte seadetes välja (`[summary] enabled = false`). Siis ei lähe midagi internetti.

---

## 3. Paigaldus

### Koodi allalaadimine

Repo on avalik, GitHubi kontot pole vaja. Kloonimiseks:

```bash
git clone https://github.com/jubejuss/videotrans.git ~/Developer/videotrans
```

Windowsis (PowerShell):
```powershell
git clone https://github.com/jubejuss/videotrans.git $HOME\Developer\videotrans
```

Teine võimalus: GitHubis **Code → Download ZIP** ja paki lahti samasse kohta. ZIP-iga saad aga uuendused ainult uue ZIP-i abil, Gitiga piisab `git pull`-ist (vt [Uuendamine](#8-uuendamine)).

> **Ära liiguta ega kustuta seda kausta pärast paigaldust.** Paigaldus viitab otse sellele kaustale (`pip install -e`), nii et muudatused ja uuendused jõuavad kohe kasutusse. Kui kausta liigutad, käivita paigaldus uuesti.

### 3A. macOS

#### Eeldused (tee käsitsi üks kord)

1. **Xcode'i käsureatööriistad** (vajalik Giti ja Homebrew jaoks). Terminalis:
   ```bash
   xcode-select --install
   ```
   Kui need on juba olemas, ütleb käsk nii, ja võid edasi minna.
2. **Homebrew** (<https://brew.sh>). Terminalis:
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```
   Paigaldus küsib sinu Maci parooli. Lõpus näitab see kahte käsku, mis lisavad `brew` `PATH`-i (`echo ... >> ~/.zprofile` ja `eval ...`). Käivita need või ava uus terminaliaken.
3. **Claude Code** (valikuline, kokkuvõtte ja video-analüüsi jaoks): vt [Claude Code](#claude-code-valikuline).

Kõik muu paigaldab `install.sh` ise Homebrew kaudu, kui seda veel pole:

| Mida | Kuidas |
|---|---|
| ffmpeg | `brew install ffmpeg` |
| whisper.cpp (`whisper-cli`) | `brew install whisper-cpp` |
| Python 3.11+ | `brew install python@3.12`, kui sobivat versiooni pole (macOS-i oma Python 3.9 on liiga vana) |
| Pythoni keskkond, mudelid, Videotrans.app | vt allpool |

#### Paigaldamine

```bash
cd ~/Developer/videotrans
./install.sh --multilang
```

`install.sh` teeb järgmist:
- paigaldab Homebrew kaudu ffmpegi, whisper.cpp ja vajadusel Python 3.12;
- loob Pythoni virtuaalkeskkonna `~/.local/share/videotrans/venv` ja käsu `~/.local/bin/videotrans`;
- laadib kausta `~/tools/whisper-models/` alla mudelid. Juba olemasolevaid faile uuesti alla ei laadita.
  - `taltech-et-verbatim-ggml.bin`: eesti keele mudel, umbes 1,6 GB;
  - `ggml-silero-v6.2.0.bin`: VAD, umbes 1 MB;
  - `ggml-large-v3-turbo-q5_0.bin`: muud keeled ja keele tuvastus, umbes 550 MB. See laaditakse ainult `--multilang` korral.
- loob lohistamiseks rakenduse **Videotrans.app** kausta `/Applications` (kui sinna pole kirjutamisõigust, siis `~/Applications`).

Kui `~/.local/bin` pole sinu `PATH`-is, lisa see faili `~/.zshrc`:
```bash
export PATH="$HOME/.local/bin:$PATH"
```

### 3B. Windows

1. Klooni repo (vt eespool) või kopeeri kaust `videotrans` Windowsi arvutisse (näiteks `C:\Users\<nimi>\Developer\videotrans`).
2. Topeltklõpsa failil **`install.cmd`**. Muude keelte mudeli saad juurde, kui käivitad PowerShellis:
   ```powershell
   cd $HOME\Developer\videotrans
   powershell -ExecutionPolicy Bypass -File .\install.ps1 -MultiLang
   ```
3. Kokkuvõtte ja video-analüüsi jaoks paigalda Claude Code ja logi sisse (valikuline):
   ```powershell
   winget install -e --id Git.Git        # Claude Code vajab Windowsis Git for Windowsit
   irm https://claude.ai/install.ps1 | iex
   claude                                 # esimesel käivitusel logi sisse
   ```

`install.ps1` teeb järgmist:
- paigaldab wingetiga **Python 3.12** ja **ffmpegi**, kui neid veel pole;
- loob virtuaalkeskkonna `%LOCALAPPDATA%\videotrans\venv` ja lisab käsu `videotrans` kasutaja `PATH`-i (kehtib uutes akendes);
- laadib whisper.cpp Windowsi versiooni GitHubist kausta `%LOCALAPPDATA%\videotrans\whisper`. Kui arvutis on **NVIDIA** videokaart, võetakse **CUDA**-versioon (Maci Metali asemel), muidu CPU-versioon. CPU-versiooni sundimiseks: `.\install.ps1 -Cpu`;
- laadib mudelid samamoodi nagu Macis kausta `%USERPROFILE%\tools\whisper-models`;
- teeb lohistamiseks otsetee **Videotrans** töölauale ja paremklõpsu menüüsse **Saada** (Send to).

Kui winget puudub (vanem Windows 10), paigalda enne [App Installer](https://apps.microsoft.com/detail/9NBLGGH4NNS1) või Python ja ffmpeg käsitsi.

### Kontroll

```bash
videotrans doctor
```
Kõik kohustuslikud read peavad olema märgiga ✓. Valikulise osa (üldine mudel, Claude) puudumine ei takista eestikeelset kõnetuvastust.

---

## 4. Kasutamine

### A. Lohistades (lihtsaim)

**macOS**

1. Ava Finderis **Applications** ja lohista **Videotrans.app** Docki.
2. Lohista üks või mitu videot Docki ikoonile. Kui klõpsad ikoonil, avaneb failivalija.
3. Töö käib taustal. Mitu faili töödeldakse järjest, mitte samal ajal.
4. Iga faili valmimisel tuleb macOS-i teavitus ja Finder näitab valmis faile.

Töö käiku saab jälgida logist:
```bash
tail -f ~/Library/Logs/videotrans.log
```

Esimesel käivitusel võib macOS küsida luba teavitusteks või ligipääsuks kaustadele (näiteks Allalaadimised või OneDrive). Luba need.

**Windows**

1. Lohista üks või mitu videot töölaual ikoonile **Videotrans**. Teine võimalus: vali failid Exploreris, tee paremklõps ja vali **Saada → Videotrans** (Windows 11-s **Kuva rohkem suvandeid → Saada**).
2. Avaneb konsooliaken, kus on näha töö käik. Mitu faili töödeldakse järjest.
3. Iga faili valmimisel tuleb Windowsi teavitus ja Explorer näitab valmis faile. Kui kõik õnnestus, sulgub aken ise. Vea korral jääb aken lahti, et saaksid veateadet lugeda.
4. Kui teed ikoonil topeltklõpsu, avaneb failivalija.

Ära sulge konsooliakent enne lõppu, muidu töö katkeb. Juba tehtud osa (näiteks kõnetuvastus) jääb vahemällu ja järgmine kord jätkatakse sealt.

### B. Terminalis

```bash
videotrans video.mp4                        # keel tuvastatakse automaatselt
videotrans -l et loeng.mp4                  # keel ette antud (kiirem, ei tuvasta)
videotrans -l en intervjuu.m4a              # ka helifailid
videotrans -o ~/Desktop/tulemused *.mp4     # väljund teise kausta
videotrans kaust/                           # kõik kaustas olevad video- ja helifailid
videotrans --no-summary -f srt,vtt video.mov  # ainult subtiitrid, ilma Claude'ita
videotrans --force video.mp4                # tee kõik uuesti (ignoreeri vahemälu)
videotrans --vision loeng.mp4               # vaata ka videopilti (slaidid, nimed ekraanil)
```

| Võti | Tähendus |
|---|---|
| `-l`, `--lang` | keel: `auto` (vaikimisi), `et`, `en`, `ru`, `fi` jne |
| `-o`, `--out` | väljundkaust (vaikimisi video kõrval) |
| `-f`, `--formats` | väljundvormingud komadega eraldatult: `srt,vtt,md,txt` |
| `--no-summary` | ära koosta kokkuvõtet ega peatükke |
| `--provider` | kokkuvõtte ja video-analüüsi keelemudel: `claude` (vaikimisi) või `chatgpt` |
| `--vision` / `--no-vision` | video-analüüs sisse/välja selle käivituse jaoks (vaikimisi seadistuse järgi, algselt väljas) |
| `--force` | kustuta selle faili vahetulemused ja tee kõik uuesti |
| `--notify` | süsteemi teavitus lõpus (macOS, Windows) |
| `--reveal` | näita valmis faile Finderis / Exploreris |
| `--choose` | kui faile pole antud, ava failivalija |
| `--pause-on-error` | vea korral oota lõpus Enterit (Windowsi otsetee kasutab seda) |

Toetatud failitüübid: `.mp4 .mov .m4v .mkv .webm .avi .mp3 .m4a .wav .aac .flac .ogg`.

Kui failinimes või kaustas on tühikuid, pane tee jutumärkidesse: `videotrans ~/Downloads/"koosolek 12.03.mp4"` (macOS-is töötab ka faili lohistamine terminaliaknasse).

#### Näited olukordade kaupa

**macOS (Terminal)**

```bash
# Eestikeelne loeng: subtiitrid, transkriptsioon, kokkuvõte ja peatükid video kõrvale
videotrans -l et ~/Downloads/loeng.mp4

# Slaididega ettekanne: nimed ja terminid kontrollitakse ka slaididelt üle
videotrans -l et --vision ~/Downloads/ettekanne.mp4

# Ingliskeelne veebiseminar, tulemused töölauale eraldi kausta
videotrans -l en -o ~/Desktop/veebiseminar ~/Downloads/webinar.mp4

# Konfidentsiaalne koosolek: ainult subtiitrid ja tekst, midagi ei lähe internetti
videotrans -l et --no-summary -f srt,txt ~/Documents/koosolek.m4a

# Terve kaust korraga (kõik video- ja helifailid järjest)
videotrans -l et ~/Movies/koolitus/

# Tarkvara tutvustus / ekraanisalvestus: tundlikum stseenituvastus eraldi seadistusfailiga
mkdir -p ~/.config/videotrans
printf '[vision]\nscene_threshold = 0.1\n' > ~/.config/videotrans/ekraan.toml
VIDEOTRANS_CONFIG=~/.config/videotrans/ekraan.toml videotrans -l et --vision ~/Desktop/demo.mov

# Tulemus tuli vale, tee nullist uuesti
videotrans --force -l et ~/Downloads/loeng.mp4
```

**Windows (PowerShell)**

```powershell
# Eestikeelne loeng
videotrans -l et $HOME\Downloads\loeng.mp4

# Slaididega ettekanne koos video-analüüsiga
videotrans -l et --vision $HOME\Downloads\ettekanne.mp4

# Ingliskeelne veebiseminar, tulemused töölauale
videotrans -l en -o $HOME\Desktop\veebiseminar $HOME\Downloads\webinar.mp4

# Konfidentsiaalne koosolek ilma Claude'ita
videotrans -l et --no-summary -f srt,txt $HOME\Documents\koosolek.m4a

# Ekraanisalvestus: tundlikum stseenituvastus
New-Item -ItemType Directory -Force $HOME\.config\videotrans | Out-Null
Set-Content $HOME\.config\videotrans\ekraan.toml "[vision]`nscene_threshold = 0.1"
$env:VIDEOTRANS_CONFIG = "$HOME\.config\videotrans\ekraan.toml"
videotrans -l et --vision $HOME\Desktop\demo.mp4
Remove-Item Env:VIDEOTRANS_CONFIG     # tagasi tavaseadistusele
```

`VIDEOTRANS_CONFIG` asendab põhiseadistuse selle käivituse jaoks (seadeid ei liideta). Kui sul on põhiseadistuses muid muudatusi, kopeeri need ka eraldi faili. Lihtsam: `videotrans --vision --screen-recording demo.mp4` teeb sama ühe lülitiga (lisaks vaadatakse kõiki kaadreid, mitte ainult võtmekaadreid, sest ekraanisalvestustes on neid harva). Kui teed ekraanisalvestusi sageli, pane `scene_threshold = 0.1` ja `keyframes_only = false` lihtsalt põhiseadistusse (vt [Seadistus](#6-seadistus-valikuline)).

---

### C. Video-analüüs (valikuline)

Kõnetuvastus kuuleb nimesid ja termineid sageli valesti („tal tehh“ → TalTech). Kui videos on slaidid, ekraanisalvestus või nimesildid, saab rakendus need kaadritelt üle kontrollida.

```bash
videotrans --vision loeng.mp4
```

Mis toimub:
1. ffmpeg võtab videost kaadrid: igal stseenivahetusel (uus slaid, uus kaader) ja vähemalt iga 30 sekundi järel, kokku kuni 40 vähendatud JPEG-pilti.
2. `claude -p` vaatab kaadrid koos transkriptsiooniga läbi ja tagastab
   - parandused: ainult sõnad, mille õige kuju on ekraanil selgelt kirjas (nimed, terminid, lühendid, numbrid);
   - lühikirjelduse sellest, mis ekraanil on.
3. Parandused rakenduvad enne subtiitrite tegemist. Ekraanikirjeldus antakse kaasa kokkuvõtte koostamisel.
4. Faili `nimi.md` lõppu tuleb loetelu „Video põhjal parandatud“, kust näed, mida muudeti.

**Kasutajaliidese tutvustused.** Kui kõneleja osutab ekraanile („vajutad siia“, „siit avaneb see“, „click here“), võetakse just nendel hetkedel lisakaadrid (kuni 30). Claude tuvastab, millist nuppu, menüüd, välja või vaadet mõeldi, ning
- MD-transkriptsioonis lisatakse selle koha juurde märge, nt `vajutad siia. _[→ nupp „Ekspordi“ (paremas alanurgas)]_`;
- kokkuvõttes ja peatükkides nimetatakse konkreetne nupp või menüü, mitte „siit“.

Subtiitritesse ja TXT-faili neid märkeid ei lisata. Kui kaadrilt ei selgu, millele osutati, jäetakse märge ära. Ekraanisalvestustes on stseenivahetused väikesed (avaneb dialoog), seega tasub seadetes panna `scene_threshold = 0.1`.

Kui video-analüüs ebaõnnestub, tehakse kõik muu ikkagi ära. Helifailide puhul jäetakse see vahele.

Arvesta, et kaadrid saadetakse Claude'ile (kõnetuvastus ise jääb sinu arvutisse). See lisab ühe Claude'i päringu ja ~1–3 minutit faili kohta.

Kui tahad, et lohistamine (**Videotrans.app** või Windowsi otsetee **Videotrans**) teeks seda alati, lülita see seadetes sisse (vt allpool `[vision]`).

## 5. Tulemused

Failid tekivad video kõrvale (või kausta, mille andsid `-o`-ga):

| Fail | Sisu | Kasutus |
|---|---|---|
| `nimi.et.srt` | subtiitrid | YouTube, VLC, videotöötlusprogrammid |
| `nimi.et.vtt` | subtiitrid (WebVTT) | veebileht (`<track>`) |
| `nimi.md` | kokkuvõte, peatükid koos iga peatüki kokkuvõttega ja transkriptsioon lõikudena ajatemplitega | lugemiseks, märkmeteks, repos |
| `nimi.txt` | puhas tekst lõikudena | kopeerimiseks, edasiseks töötluseks |
| `nimi.md` lõpus „Video põhjal parandatud“ | ainult `--vision` korral: mis sõnad kaadrite järgi parandati | kontrolliks |
| `nimi.peatukid.txt` | kokkuvõte ja peatükid kujul `0:00 Pealkiri` | YouTube'i kirjeldusse kopeerimiseks |

Subtiitrifaili nimes on keelekood (`.et.`, `.en.`). Selle järgi tunnevad paljud mängijad keele ise ära.

**YouTube'i peatükid:** kopeeri faili `nimi.peatukid.txt` sisu video kirjeldusse. Peatükid ilmuvad, kui kanalil on täiendavad funktsioonid (Advanced features) sisse lülitatud.

---

## 6. Seadistus (valikuline)

```bash
videotrans init     # loob ~/.config/videotrans/config.toml (Windowsis %USERPROFILE%\.config\videotrans\config.toml)
```

Näide:
```toml
[asr]
threads = 8                 # rohkem lõimi = kiirem (kuni füüsiliste tuumade arvuni)
max_context = 64            # väiksem = vähem kordustsükleid pikkades salvestustes

[output]
formats = ["srt", "md"]     # ainult need vormingud
dir = "~/Desktop/transkriptsioonid"
max_line = 37               # lühemad read (nt mobiili jaoks)

[summary]
enabled = false             # kokkuvõte vaikimisi välja

[vision]
enabled = true              # video-analüüs alati sisse (ka lohistamisel)
max_frames = 60             # rohkem kaadreid pikkade slaidiesitluste jaoks
scene_threshold = 0.1       # ekraanisalvestuste jaoks (väiksemad muutused loevad)
```

Kõik väljad ja vaikeväärtused on kommentaaridena kirjas ka failis, mille `videotrans init` loob. Teise seadistusfaili saab anda keskkonnamuutujaga `VIDEOTRANS_CONFIG`.

| Jaotis | Väli | Vaikimisi | Tähendus |
|---|---|---|---|
| `[asr]` | `whisper_bin` | `whisper-cli` | whisper.cpp programm (nimi või täielik tee) |
| | `ffmpeg_bin` | `ffmpeg` | ffmpeg programm |
| | `model_et` | `~/tools/whisper-models/taltech-et-verbatim-ggml.bin` | eesti keele mudel |
| | `model_multi` | `~/tools/whisper-models/ggml-large-v3-turbo-q5_0.bin` | muude keelte ja keele tuvastuse mudel |
| | `vad_model` | `~/tools/whisper-models/ggml-silero-v6.2.0.bin` | VAD-mudel |
| | `threads` | `6` | lõimede arv (kuni füüsiliste tuumade arvuni) |
| | `max_context` | `64` | väiksem = vähem kordustsükleid pikkades salvestustes |
| | `timeout_hours` | `6.0` | kõnetuvastuse ajapiir ühe faili kohta |
| `[output]` | `formats` | `["srt", "vtt", "md", "txt"]` | väljundvormingud |
| | `dir` | `""` | väljundkaust; tühi = video kõrvale |
| | `max_line` | `42` | subtiitri rea pikkus märkides |
| | `max_duration` | `7.0` | subtiitri suurim kestus sekundites |
| (ülemine tase) | `provider` | `"claude"` | kokkuvõtte ja video-analüüsi keelemudel: `"claude"` või `"chatgpt"` |
| `[summary]` | `enabled` | `true` | kokkuvõte ja peatükid |
| | `provider` | `""` | ainult kokkuvõtte pakkuja; tühi = ülemine `provider` |
| | `command` | `[]` | oma käsk; tühi = pakkuja vaikekäsk (`claude -p …` või `codex exec …`) |
| | `timeout_s` | `600` | ajapiir sekundites |
| `[vision]` | `enabled` | `false` | video-analüüs vaikimisi sisse (ka lohistamisel) |
| | `provider` | `""` | ainult video-analüüsi pakkuja; tühi = ülemine `provider` |
| | `command` | `[]` | oma käsk; tühi = pakkuja vaikekäsk (kaadrite kaust või pildid lisatakse ise) |
| | `interval_s` | `30.0` | vähemalt üks kaader iga N sekundi järel |
| | `scene_threshold` | `0.3` | stseenivahetuse tundlikkus; väiksem = rohkem kaadreid. **Ekraanisalvestustele `0.1`** |
| | `min_gap_s` | `2.0` | kahe kaadri vähim vahe sekundites |
| | `max_frames` | `40` | kaadrite ülempiir video kohta |
| | `ui_moments` | `true` | lisakaadrid hetkedel, kui kõneleja osutab ekraanile („vajutad siia“) |
| | `max_ui_frames` | `30` | osutamishetkede kaadrite ülempiir |
| | `width` | `768` | kaadri laius pikslites |
| | `timeout_s` | `900` | ajapiir sekundites |
| (ülemine tase) | `cache_dir` | süsteemi vahemälukaust | vahemälu asukoht (vt allpool) |

---

## 7. Vahemälu

Vahetulemused (kõnetuvastus, kokkuvõte ja video-analüüs) salvestatakse kausta `~/Library/Caches/videotrans/<id>/` (Windowsis `%LOCALAPPDATA%\videotrans\cache\<id>\`). Kui käivitad sama faili uuesti, näiteks teises vormingus või teise väljundkausta, valmivad tulemused sekunditega. Suur helifail kustutatakse pärast töötlust.

Kogu vahemälu kustutamiseks:
```bash
rm -rf ~/Library/Caches/videotrans                                  # macOS
Remove-Item -Recurse $env:LOCALAPPDATA\videotrans\cache              # Windows (PowerShell)
```

---

## 8. Uuendamine

Kui kloonisid repo Gitiga:

```bash
cd ~/Developer/videotrans
git pull
```

Pythoni koodi muudatused hakkavad kehtima kohe. Kui uuendus muudab paigaldust (uued mudelid, `install.sh` / `install.ps1` muudatused), käivita paigaldus uuesti: macOS-is `./install.sh --multilang`, Windowsis `install.cmd -MultiLang`. Juba olemasolevaid mudeleid uuesti alla ei laadita.

whisper.cpp uuendamine: macOS-is `brew upgrade whisper-cpp`; Windowsis kustuta kaust `%LOCALAPPDATA%\videotrans\whisper` ja käivita `install.cmd` uuesti.

---

## 9. Tõrkeotsing

| Sümptom | Lahendus |
|---|---|
| `videotrans: command not found` | lisa `~/.local/bin` `PATH`-i (vt paigaldus) või käivita `./install.sh` uuesti |
| `whisper-cli puudub` / `ffmpeg puudub` | macOS: `brew install whisper-cpp ffmpeg`; Windows: käivita `install.cmd` uuesti ja ava uus aken |
| Windows: `videotrans` pole tuntud käsk | ava uus PowerShelli aken (PATH uueneb ainult uutes akendes) |
| Windows: kõnetuvastus on väga aeglane | NVIDIA kaardi korral kontrolli, et `videotrans doctor` näitab kausta `%LOCALAPPDATA%\videotrans\whisper`; kustuta see kaust ja käivita `install.cmd` uuesti, et saada CUDA-versioon. Ilma NVIDIA kaardita kasuta `-l et`, et keele tuvastus vahele jääks |
| Windows: CUDA-versioon annab vea käivitamisel | uuenda NVIDIA draiverit või paigalda CPU-versioon: kustuta `%LOCALAPPDATA%\videotrans\whisper` ja käivita `.\install.ps1 -Cpu` |
| Windows: teavitust ei tule | kontrolli, et teavitused on Windowsi seadetes lubatud (PowerShell kui saatja); failid tehakse ikka valmis |
| `Whisperi mudel puudub` | `./install.sh` (eesti) või `./install.sh --multilang` (muud keeled) |
| Ingliskeelne video tuli eesti keeles | üldine mudel puudub, nii et tööriist eeldas eesti keelt: `./install.sh --multilang` või `-l en` |
| Vale keel tuvastati | anna keel ette: `-l et` |
| Kokkuvõtet pole, failis `.md` ainult transkriptsioon | kontrolli, et `claude -p "tere"` (või ChatGPT puhul `codex login status`) vastab terminalis: paigaldatud, sisse logitud, plaan lubab; muidu kasuta `--no-summary` |
| Vahetasin pakkujat, aga kokkuvõte jäi samaks | varasem kokkuvõte on vahemälus; tee uuesti `--force` abil |
| Kordused või mõttetu tekst vaiksetes kohtades | kontrolli, et VAD-mudel on olemas (`videotrans doctor`); vajadusel vähenda `max_context` (nt 32) |
| `faili ei saanud lugeda/pilvest alla laadida` | ava fail Finderis või vali **Download Now**; kontrolli võrku |
| Lohistamisel ei juhtu midagi | vaata `~/Library/Logs/videotrans.log`; macOS võib küsida luba kausta lugemiseks |
| Video-analüüs ei paranda midagi | parandatakse ainult siis, kui õige kuju on kaadril selgelt kirjas; slaidirohke video puhul suurenda `max_frames` või vähenda `scene_threshold` |
| Tahan tulemused nullist uuesti | `videotrans --force video.mp4` |

---

## 10. Eemaldamine

```bash
rm -rf ~/.local/share/videotrans ~/.local/bin/videotrans /Applications/Videotrans.app ~/Applications/Videotrans.app \
       ~/Library/Caches/videotrans ~/.config/videotrans ~/Library/Logs/videotrans.log
```
Windowsis (PowerShell):
```powershell
Remove-Item -Recurse $env:LOCALAPPDATA\videotrans, $HOME\.config\videotrans
Remove-Item "$([Environment]::GetFolderPath('Desktop'))\Videotrans.lnk", "$([Environment]::GetFolderPath('SendTo'))\Videotrans.lnk"
```
ning eemalda kasutaja `PATH`-ist `%LOCALAPPDATA%\videotrans\bin`.

Mudelid kaustas `~/tools/whisper-models/` (Windowsis `%USERPROFILE%\tools\whisper-models`) jäävad alles, sest neid võivad kasutada ka teised tööriistad. Kui neid pole vaja, kustuta kaust käsitsi. Lõpuks kustuta ka kloonitud kaust `videotrans`.

---

## 11. Arendus

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

Ülesehitus:
```
src/videotrans/
  cli.py        käsurida ja töövoog (process)
  asr.py        heli eraldamine, keele tuvastus, whisper.cpp, järeltöötlus
  subtitles.py  segmenteerimine, SRT/VTT/MD/TXT
  llm.py        keelemudeli käsud: Claude Code (claude -p) või ChatGPT (codex exec)
  summary.py    kokkuvõte ja peatükid
  vision.py     valikuline video-analüüs: kaadrid + parandused
  config.py     ~/.config/videotrans/config.toml
  osutil.py     platvormi erisused: kaustad, programmide leidmine, teavitus, Finder/Explorer
  gui.py        graafiline rakendus (PySide6); töö käib `videotrans --progress` alamprotsessina
  runtime.py    rakenduse keskkond: kaasapandud programmid, Claude Code'i ja Codexi kontroll, CUDA allalaadimine
  models.py     mudelite allalaadimine (jätkub katkestusest)
packaging/      paigaldajate ehitus (PyInstaller, DMG, Inno Setup); vt allpool
tests/          testid võltsitud whisper-cli-ga
install.sh      macOS: paigaldus, mudelid ja Videotrans.app
install.ps1     Windows: paigaldus, whisper.cpp, mudelid ja otseteed (install.cmd käivitab selle)
```

Testid kasutavad võltsitud `whisper-cli` skripti ja käivituvad macOS-is ning Linuxis. Windowsi eriosa (kaustad, `.cmd`-failide leidmine, teavitus, Explorer) testitakse platvormi võltsides.

### Graafiline rakendus ja paigaldajad

Rakendus arenduskeskkonnas:
```bash
.venv/bin/pip install -e '.[dev,gui]'
.venv/bin/videotrans-gui
```

Paigaldajad ehitab GitHub Actions (`.github/workflows/build.yml`): käsitsi **Actions → build → Run workflow** või sildiga, mis lisab failid ka väljalaskesse:
```bash
git tag v0.2.0 && git push origin v0.2.0
```

Mis sisse läheb:
- **macOS** (`macos-latest`, Apple Silicon): whisper.cpp ehitatakse lähtekoodist staatiliselt (Metal sees), ffmpeg/ffprobe on staatilised binaarid ([eugeneware/ffmpeg-static](https://github.com/eugeneware/ffmpeg-static)). Tulemus on `Videotrans.app` ad-hoc allkirjaga DMG-s.
- **Windows** (`windows-latest`): whisper.cpp ametlik CPU-väljalase ja staatiline ffmpeg; Inno Setup teeb kasutajapõhise paigaldaja (`%LOCALAPPDATA%\Programs\Videotrans`). NVIDIA kiirenduse (CUDA) laadib rakendus vajadusel ise juurde.
- Versioonid on failis `packaging/versions.env`. Mudeleid paigaldajas pole: need laaditakse esimesel käivitusel.
- Mõlemas töös käivitub kiirtest (`packaging/smoke_test.sh`): pakendatud käsureatööriist transkribeerib väikese mudeliga näidisfaili.

Lokaalselt Macis:
```bash
.venv/bin/pip install -e '.[build]' cmake
bash packaging/fetch_tools_mac.sh
.venv/bin/pyinstaller --noconfirm packaging/videotrans.spec
bash packaging/make_dmg.sh
```

**Allkirjastamine.** Ilma allkirjata hoiatavad macOS (Gatekeeper) ja Windows (SmartScreen) esimesel avamisel; mööda saamise juhis on [Kiirstardis](#kiirstart-rakendus-soovitatav) ning paigaldajate kõrval failides `README-FIRST-*.txt`. Hoiatuste kaotamiseks on vaja:
- macOS: Apple Developer Program (99 USD aastas), Developer ID sertifikaat, allkiri `codesign --options runtime` ja notariseerimine `xcrun notarytool`;
- Windows: koodiallkirjastamise sertifikaat (nt Azure Trusted Signing) ja `signtool`.
Mõlema jaoks saab lisada sammud `build.yml`-i, kui sertifikaadid on GitHubi saladustes olemas.

**Tulevikuplaanid.** Uute funktsioonide ideed ja nende staatus on failis [ROADMAP.md](ROADMAP.md).
