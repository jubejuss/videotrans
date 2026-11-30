# videotrans

Video- või helifailist subtiitrid (SRT/VTT), transkriptsioon (Markdown/tekst), kokkuvõte ja peatükid. Kõnetuvastus käib kohalikult sinu Macis.

Kasutab samu tööriistu, mis loengute töövoog `loengud`, aga on sellest täiesti sõltumatu:

- **whisper.cpp** (`whisper-cli`) jookseb Apple'i graafikaprotsessoril (Metal). 1,5 tunni salvestuse töötlemine võtab M1-l umbes 5 minutit.
- **Eesti keele jaoks kasutatakse TalTechi mudelit** `TalTechNLP/whisper-large-v3-turbo-et-verbatim-2604` (GGML). Muude keelte ja keele tuvastamise jaoks on üldine Whisper large-v3-turbo.
- **Silero VAD** jätab vaikuse ja taustamüra vahele, nii et mudel mõtleb vähem teksti juurde.
- **Järeltöötlus** eemaldab kordustsüklid (sama fraas vähemalt 3 korda järjest) ja mürasõnad ning jaotab ühele ajatemplile kokku kuhjunud sõnad ühtlaselt.
- **Subtiitrid** on kuni 2 rida, rea kohta kuni 42 märki ja kestusega kuni 7 sekundit. Tekst murtakse eelistatult lause või koma järelt.
- **Kokkuvõtte ja peatükid** koostab `claude -p` (Claude Code). Peatükid on YouTube'i vormingus ja need võib otse kirjeldusse kopeerida.

## Paigaldus

```bash
brew install ffmpeg whisper-cpp
cd ~/Developers/videotrans
./install.sh               # tööriist, eesti mudel, VAD ja Videotrans.app
./install.sh --multilang   # lisaks muud keeled ja keele tuvastus (~550 MB)
videotrans doctor
```

Kui mudelid on juba olemas kaustas `~/tools/whisper-models` (näiteks loengute töövoost), siis neid uuesti alla ei laadita.

## Kasutus

**Lohistades:** lohista video ikoonile `~/Applications/Videotrans.app`. Ikooni võib panna ka Docki. Töö käib taustal. Kui see on valmis, ilmub teavitus ja valmis failid avatakse Finderis. Logi on failis `~/Library/Logs/videotrans.log`.

**Terminalis:**
```bash
videotrans video.mp4                  # keel tuvastatakse automaatselt
videotrans -l et loeng.mp4            # keel antud ette
videotrans -l en -o ~/Desktop/out *.mp4
videotrans --no-summary -f srt,vtt video.mov
videotrans kaust/                     # kõik kaustas olevad videod
```

Tulemused tekivad video kõrvale:

| Fail | Sisu |
|---|---|
| `nimi.et.srt`, `nimi.et.vtt` | subtiitrid (keelekood failinimes) |
| `nimi.md` | kokkuvõte, peatükid ja transkriptsioon lõikudena ajatemplitega |
| `nimi.txt` | puhas tekst |
| `nimi.peatukid.txt` | YouTube'i kirjelduse jaoks: kokkuvõte ja peatükid kujul `0:00 …` |

Vahetulemused jäävad vahemällu kausta `~/Library/Caches/videotrans/`. Kui käivitad sama faili uuesti, tehakse kohe valmis ainult väljundfailid. Kõik uuesti töötlemiseks lisa `--force`.

Ka OneDrive'i või iCloudi „ainult pilves“ failid laaditakse vajadusel automaatselt alla.

## Seadistus

`videotrans init` loob faili `~/.config/videotrans/config.toml`. Kõik selle väljad on valikulised: mudelite teed, lõimede arv, väljundvormingud, subtiitrite rea pikkus ning kokkuvõtte käsk.

## Arendus

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest
```
