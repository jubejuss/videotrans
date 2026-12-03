# Tulevikuplaanid

Siia kogume ideid ja plaanitud funktsioone, mida `videotrans` võiks tulevikus osata. Iga punkti juures on kirjeldus, põhjendus, eeltingimused, hinnanguline maht ja staatus.

Staatused: **idee** (arutlusel), **plaanis** (otsustatud teha), **töös**, **ootel** (ootab välist otsust või ressurssi), **valmis**.

Uue idee lisamiseks kopeeri allolev mall ja täida see.

```markdown
## N. Pealkiri

- **Kirjeldus:** mida funktsioon teeb.
- **Miks:** mis probleemi see lahendab.
- **Eeltingimused:** mida on enne vaja.
- **Hinnanguline maht:** väike / keskmine / suur, soovi korral lisamärkus.
- **Staatus:** idee / plaanis / töös / ootel / valmis.
```

---

## 1. Rääkijate eristamine

- **Kirjeldus:** transkriptsioonis ja subtiitrites märgitakse, kes räägib (Rääkija 1, Rääkija 2, Rääkija 3 …). Diarisatsioon käib kohapeal sinu arvutis (sherpa-onnx või pyannote), nii et heli ei lahku arvutist. Meetod on keelest sõltumatu, töötab ka eesti keelega. Lisavõimalusena saab video-analüüs (vision) pakkuda rääkijatele nimesid, näiteks Teamsi nimesiltide või koosoleku alguse tutvustuste põhjal.
- **Miks:** koosolekute transkriptsioon on ilma rääkijateta raskesti loetav, ja kokkuvõttes ei saa öelda, kes mida ütles või lubas.
- **Eeltingimused:** diarisatsioonimudeli valik ja test eestikeelsete salvestustega; paigaldus kasvab umbes 50–100 MB võrra.
- **Piirangud:** üksteisest üle rääkimist eristatakse halvasti; sarnaste häältega rääkijad võivad kokku sulada. Nimede pakkumine vajab video-analüüsi ja seal nähtavat teavet.
- **Hinnanguline maht:** keskmine.
- **Staatus:** idee, **soovitatud esimesena**.

## 2. Teamsi transkriptsiooni import

- **Kirjeldus:** Teamsi koosoleku transkriptsiooni faili (`.vtt` või `.docx`) saab anda kaasa ning rääkijate nimed võetakse sealt ajatemplite järgi üle. Kõnetuvastus ise jääb `videotrans`-i omaks (parem eesti keel), Teamsist tulevad ainult nimed.
- **Miks:** Teams teab täpselt, kes rääkis, aga tema eestikeelne tekst on nõrk. Kahe allika kokku panemine annab õiged nimed ja hea teksti.
- **Eeltingimused:** koosolekul peab transkriptsioon olema sisse lülitatud ja kasutajal peab olema õigus faili alla laadida. Hiljem võimalik automaatne tõmbamine Microsoft Graph API kaudu, aga see vajab organisatsiooni administraatori nõusolekut.
- **Hinnanguline maht:** väike–keskmine (failiimport); Graph API lisaks keskmine.
- **Staatus:** idee.

## 3. Brauseripõhine serveriversioon

- **Kirjeldus:** `videotrans` töötab organisatsiooni serveris või pilves ja seda kasutatakse brauserist (nt üle VPN-i), ilma et kellegi arvutisse oleks vaja midagi paigaldada. Sisaldab organisatsiooni ühekordset sisselogimist (SSO), tööde järjekorda, üles laaditud ja valmis failide automaatset kustutamist, Anthropicu API võtit organisatsiooni kontolt ning andmekaitse kokkulepet. Pakendatakse Dockerisse.
- **Miks:** kõik kolleegid saavad tööriista kasutada ilma paigalduse, mudelite allalaadimise ja isikliku Claude'i kontota; haldus ja uuendused on ühes kohas.
- **Eeltingimused:** server või pilveteenus; GPU on tungivalt soovitatav (protsessoril on kõnetuvastus mitu korda aeglasem); organisatsiooni Anthropicu API võti; IT ja andmekaitse kooskõlastus.
- **Hinnanguline maht:** suur.
- **Staatus:** idee.

## 4. Kokkuvõtte alternatiivsed mudelid

- **Kirjeldus:** kokkuvõtte ja peatükkide tegemiseks saab `claude` käsurea asemel kasutada otse Anthropicu API võtit või ChatGPT / OpenAI mudelit. Valik tehakse seadetes.
- **Tehtud:** ChatGPT on valitav pakkuja (rakenduses **Keelemudel**, käsureal `--provider chatgpt`, seadetes `provider = "chatgpt"`). Kasutatakse OpenAI Codex CLI-d (`codex exec`), sisselogimine ChatGPT kontoga rakenduse seest, video-analüüs töötab samuti (kaadrid lisatakse piltidena). Codex toetab ka OpenAI API võtit (`codex login --with-api-key`).
- **Alles:** otse Anthropicu või OpenAI API võtmega töötamine ilma käsureatööriistata (serveriversiooni jaoks, punkt 3); võtme hoidmine süsteemi võtmehoidlas.
- **Miks:** kõigil pole Claude Code'i tellimust; organisatsioonil võib olla juba olemas OpenAI või Anthropicu API leping. API võti on ka serveriversiooni (punkt 3) eeldus.
- **Eeltingimused:** API võtme turvaline hoidmine (süsteemi võtmehoidla või keskkonnamuutuja, mitte seadete fail); sama viip peab andma eri mudelitega võrreldava tulemuse.
- **Hinnanguline maht:** väike–keskmine.
- **Staatus:** töös (ChatGPT valmis, otsene API võti alles).

## 5. Installerite allkirjastamine

- **Kirjeldus:** macOS-i rakendus allkirjastatakse Apple Developer ID-ga ja notariseeritakse, Windowsi paigaldaja allkirjastatakse koodiallkirjastamise sertifikaadiga (nt Azure Trusted Signing). Sammud lisatakse GitHub Actionsi ehitusse.
- **Miks:** praegu hoiatavad Gatekeeper ja SmartScreen esimesel avamisel ning kasutaja peab hoiatusest käsitsi mööda minema. Allkirjaga paigaldus on lihtsam ja usaldusväärsem.
- **Eeltingimused:** Apple Developer Program (99 USD aastas); Windowsi sertifikaat; mõlemad GitHubi saladustesse.
- **Hinnanguline maht:** väike (kui sertifikaadid on olemas).
- **Staatus:** idee.

## 6. Windowsi versiooni päris testimine

- **Kirjeldus:** Windowsi rakendus testitakse läbi päris arvutitel: paigaldus, mudelite allalaadimine, CUDA kiirendus NVIDIA kaardiga ja ilma, Claude Code'i paigaldus ja sisselogimine rakenduse seest, lohistamine ja „Saada → Videotrans“.
- **Miks:** Windowsi versiooni on seni kontrollitud ainult CI kiirtestiga; päris kasutuses võivad välja tulla vead, mida automaattest ei näe.
- **Eeltingimused:** ligipääs Windows 10/11 arvutile, soovitatavalt ühele NVIDIA kaardiga ja ühele ilma.
- **Hinnanguline maht:** väike–keskmine (sõltub leitud vigadest).
- **Staatus:** plaanis.
