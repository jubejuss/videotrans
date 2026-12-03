VIDEOTRANS – PAIGALDAMINE (macOS)

1. Lohista „Videotrans“ selles aknas kõrval olevasse kausta „Applications“.

2. Esimene avamine. Rakendus ei ole Apple'i poolt allkirjastatud, seega macOS hoiatab.
   Tee nii:
   - Ava Applications kaust ja topeltklõpsa Videotrans. Tuleb hoiatus – vajuta „Valmis“ / „Done“
     (mitte „Teisalda prügikasti“).
   - Ava  > Süsteemiseaded > Privaatsus ja turvalisus. Keri alla, seal on kiri
     „Videotrans blokeeriti …“. Vajuta „Ava ikkagi“ / „Open Anyway“ ja sisesta oma Maci parool.
   - Ava Videotrans uuesti ja vajuta „Ava“ / „Open“.
   Seda on vaja teha ainult üks kord.

   Kui macOS ütleb, et rakendus on „kahjustatud“ (damaged), ava Terminal ja käivita:
       xattr -dr com.apple.quarantine /Applications/Videotrans.app

3. Esimesel käivitusel laadib Videotrans alla kõnetuvastuse mudelid (~2,2 GB). Selleks on vaja
   internetti ja mõni minut aega. Hiljem töötab kõnetuvastus ilma internetita.

4. Kokkuvõtte ja peatükkide jaoks on vaja Claude Code'i ja tasulist Claude'i plaani
   (Pro, Max, Team või Enterprise). Rakenduses on nupp „Paigalda ja logi sisse…“: see paigaldab
   Claude Code'i ja avab brauseris sisselogimise, terminali pole vaja. Ilma selleta saad ikkagi subtiitrid ja transkriptsiooni.

Nõuded: Apple Silicon (M1 või uuem) Mac, macOS 13 või uuem, vähemalt 8 GB mälu.
