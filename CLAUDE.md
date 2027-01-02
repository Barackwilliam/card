# CLAUDE.md — Michango & Kadi (repo card)

Faili hili ni "kumbukumbu" ya project. Linasomwa kiotomatiki mwanzoni mwa kila session. Ni chanzo kikuu cha ukweli kuhusu project hii: lisome kwanza, liamini, na liweke likiwa sahihi.

## 🔒 SHERIA ZA KUDUMU (Claude: soma na fuata hizi kila session)

**A. Mwanzo wa session**
1. Soma faili hili lote kabla ya kufanya kitu chochote.
2. Kama sehemu zilizo chini bado zina `[placeholders]`: project hii haijaandikiwa bado. Chunguza code (folders, package.json/requirements, config files), jaza kila sehemu, commit na push, kisha nieleze kwa ufupi ulichojaza.
3. Kama faili tayari limejazwa: nieleze kwa mistari 3-5 hali ilivyo sasa na hatua inayofuata, kisha niulize tuanze na nini. Usianze kazi kabla sijajibu.
4. Usisome files nyingi bila sababu. Soma tu zinazohitajika kwa kazi iliyopo, ili kuokoa token.

**B. Wakati wa kazi**
1. Fuata Maamuzi muhimu na Conventions zilizo hapa chini. Usizijadili upya bila sababu.
2. Ukitaka kufanya kitu kinachopingana na faili hili, niulize kwanza.
3. Kabla ya mabadiliko makubwa (kufuta files, kubadilisha database schema, kubadilisha stack, ku-install dependencies mpya), nieleze mpango kwa ufupi na usubiri nikubali.
4. Kazi ikiwa na hatua nyingi, fanya hatua moja baada ya nyingine na uthibitishe kila moja inafanya kazi.
5. Majibu yawe mafupi na ya moja kwa moja. Usirudie code nzima kama umebadilisha mistari michache tu.

**C. Ku-update faili hili (kiotomatiki)**
1. Kila unapokamilisha kazi kamili (feature, bug fix, refactor, au badiliko la muundo), update faili hili KABLA ya ku-commit, na mabadiliko yake yaingie kwenye commit ile ile.
2. Sehemu za ku-update: Hali ilivyo sasa; Hatua zinazofuata; Maamuzi muhimu (uamuzi + sababu, mstari mmoja); Bugs zinazojulikana; Stack / Muundo / Commands / Env vars ikiwa zimebadilika.
3. Usi-update kwa kila badiliko dogo (typo, mstari mmoja). Ni kwa kila kazi iliyokamilika tu.
4. Nikisema "tumemaliza", fanya update ya mwisho, commit, push, kisha nionyeshe kwa ufupi ulichobadilisha.

**D. Ubora wa faili hili**
- Andika hali ya sasa tu, sio historia ("leo tulifanya…" hapana).
- Lisizidi mistari ~200. Likikaribia, fupisha na ondoa maelezo yaliyopitwa na wakati.
- Usiguse sehemu ambazo hazijabadilika.
- KAMWE usiweke password, API keys, tokens, au data binafsi humu.

**E. Git**
- Commit messages ziwe wazi, kwa mfano: `feat: ongeza login ya Google`, `fix: rekebisha hesabu ya bei`.
- Usi-push kwenye `main` moja kwa moja kama project inatumia branches. Angalia sehemu ya Conventions.
- Usi-commit `.env` au files zenye siri.

## 📌 Project ni nini
Mfumo wa kusimamia michango na kadi za harusi: orodha ya wageni (CSV), kadi yenye jina la kila mgeni, kuingiza michango (M-Pesa, Mixx, Airtel, HaloPesa, benki, taslimu) na ahadi/salio, dashibodi, na WhatsApp (kadi, vikumbusho, shukrani). Mmiliki (Des 31 2026) ameamua iwe bidhaa ya JamiiTek inayouzwa kwa kamati za harusi/matukio, ikiunganishwa na JamiiTek Manage kama LeadScout na Studio.

## 🛠️ Tech stack
- Lugha: Python (Django) + Node.js (worker ya WhatsApp)
- Frontend: Django templates (`michango/templates/`); `index.html`/`app.html` ("Kiwanda cha Kadi") = kutengeneza kadi upande wa browser (canvas + ZIP)
- Backend: Django 5.2.8, gunicorn, WhiteNoise, Pillow + reportlab (kadi na PDF)
- Database: PostgreSQL kwenye Supabase (session pooler, `DATABASE_URL`, psycopg 3); SQLite bila `DATABASE_URL`
- Auth: Django auth (`/ingia/`, `/toka/`, `/jisajili/`); kamati inaingia kwa namba ya simu kwa muundo wowote (`michango/auth.py` SimuBackend); msimamizi anaundwa na `hakikisha_msimamizi` wakati wa build
- Malipo: Pesapal API 3.0 (`michango/pesapal.py`), ada ya kifurushi tu
- Hosting / Deploy: Render free, region frankfurt (`render.yaml`, service `michango-harusi`); worker ya Node inakimbia ndani ya service hiyo hiyo (`start.sh`)
- Huduma za nje: Supabase Storage (bucket `kadi`, ya umma, kwa sababu WhatsApp inapakua kadi kwa link), WhatsApp kwa Baileys (chaguo-msingi) au Meta Cloud API, GitHub Actions (cron ya vikumbusho)

## 📁 Muundo wa project
```
config/                    # settings, urls (ingia/toka/nenosiri/admin)
michango/models.py         # Harusi (= Tukio), Kifurushi, Mwanakamati, Malipo, Mgeni, Mchango, Ujumbe (foleni), WhatsAppHali (mstari 1 kwa tukio), WhatsAppAuth
michango/views.py, urls.py # dashibodi, wageni, michango, kumbusha, whatsapp, mipangilio, cron/vikumbusho, webhook/whatsapp, afya; `harusi_au_setup` = tukio la session + ruhusa ya kamati
michango/views_wateja.py   # jisajili, matukio, tukio jipya, lipa, pesapal rudi/ipn
michango/pesapal.py, malipo.py  # mteja wa Pesapal; kuthibitisha malipo na kufungua tukio mara moja tu
michango/kadi.py, pdf.py   # kuchora kadi na PDF
michango/jumbe.py          # maandishi ya jumbe (yanatofautiana kidogo kwa kila mgeni)
michango/whatsapp.py       # backend ya Cloud API / foleni ya Baileys
michango/ingiza.py         # kuingiza wageni kutoka CSV
michango/management/commands/  # anzisha_harusi, hakikisha_msimamizi, tuma_vikumbusho
whatsapp-worker/src/       # Node Baileys: index.js (anapanga vikao), kikao.js (namba moja = tukio moja), mtumaji.js, kinga.js, auth.js (kiambishi s<id>:) + db.js (hifadhi kwa kikao)
.github/workflows/vikumbusho.yml  # cron 09:00/18:00 EAT → /cron/vikumbusho/
index.html, app.html       # Kiwanda cha Kadi (browser tu)
build.sh, start.sh, scripts/hakikisha_node.sh  # Render
```

## ▶️ Jinsi ya ku-run
```
pip install -r requirements.txt   # (cd whatsapp-worker && npm ci) kwa worker
```
```
export DEBUG=1 && python manage.py migrate && python manage.py createsuperuser
python manage.py anzisha_harusi --malipo "<maelekezo ya malipo>" && python manage.py runserver
```
```
./build.sh   # Render: install → collectstatic → migrate → msimamizi → harusi → node + npm ci
```
```
python manage.py test michango   # (cd whatsapp-worker && npm test) kwa worker
```
- Bila funguo za WhatsApp mfumo uko "hali ya majaribio": jumbe zinaandikwa kama "Jaribio", hakuna kinachotumwa.

## 🔑 Environment variables
Majina tu, bila values (`.env.example`, Render → Environment).
- `SECRET_KEY DEBUG ALLOWED_HOSTS CSRF_TRUSTED_ORIGINS SITE_URL RENDER_EXTERNAL_HOSTNAME SECURE_HSTS_SECONDS LOG_LEVEL`: msingi
- `DATABASE_URL DB_CONN_MAX_AGE DB_SSL_REQUIRE`: database
- `SUPABASE_URL SUPABASE_BUCKET SUPABASE_S3_ACCESS_KEY_ID SUPABASE_S3_SECRET_ACCESS_KEY SUPABASE_S3_REGION`: storage ya kadi
- `DJANGO_SUPERUSER_USERNAME DJANGO_SUPERUSER_PASSWORD HARUSI_MALIPO`: build ya kwanza
- `CRON_SECRET`: kulinda `/cron/vikumbusho/`
- `PESAPAL_CONSUMER_KEY PESAPAL_CONSUMER_SECRET PESAPAL_ENV PESAPAL_IPN_ID PESAPAL_EMAIL_YA_AKIBA`: malipo ya vifurushi
- `WHATSAPP_BACKEND` (`baileys` au Cloud API), `WHATSAPP_TOKEN WHATSAPP_PHONE_NUMBER_ID WHATSAPP_APP_SECRET WHATSAPP_VERIFY_TOKEN WHATSAPP_API_VERSION WHATSAPP_TEMPLATE_*`: Meta Cloud API
- `WA_VIKAO_MAX WA_KAGUA_VIKAO_SEKUNDE`: idadi ya namba hewani na kasi ya kuzipanga
- `WA_NAMBA_PAIRING WA_KUSUBIRI_MIN/MAX WA_PUMZIKO_KILA/MIN/MAX WA_KIKOMO_SAA/SIKU WA_SAA_KUANZA/MWISHO WA_MAKOSA_MFULULIZO WA_SIMAMA_DAKIKA WA_UMRI_KIKUMBUSHO_SAA WA_MAJARIBIO_MAX`: kinga za worker ya Baileys

## 🧭 Maamuzi muhimu
- Bidhaa tofauti: repo hii, Render account yake na Supabase yake, kisha iunganishwe na JamiiTek Manage (mmiliki, Des 31 2026: "Studio, leadscout, JamiiTek zote zipo kwenye repo tofauti ... ila zote zimeunganishwa na manage ya JamiiTek ... hata nikiongeza kitu kingine nitafanya hivyo"). Si app ndani ya monolith.
- Kila kamati inaunganisha namba yake ya WhatsApp (si namba ya JamiiTek); worker ya card yenyewe inakuwa multi-session (si bridge ya JamiiBot).
- Pesa za michango HAZIPITI Pesapal ya JamiiTek; Pesapal inalipisha ada ya kifurushi tu.
- Baileys ina hatari ya kufungiwa: kinga (sekunde 40-90 kati ya jumbe, pumziko kila 8, kikomo 30/saa 150/siku, saa 08-20 EAT, inasimama ikiona onyo la WhatsApp), hakuna link kwenye jumbe, ACHA/STOP inaondoa mgeni mara moja, vikumbusho ≤1/siku na ≤4 kwa mgeni.
- Session ya Baileys iko Postgres + kufuli, ili deploy isiombe QR tena na worker mbili zisitumie session moja.
- Bucket `kadi` ni ya umma kwa sababu WhatsApp inapakua kadi kwa link.
- Vikumbusho vinaendeshwa na GitHub Actions (Render free inalala; cron inaiamsha).
- Tukio linachaguliwa kwenye session (`tukio_id`) badala ya URL, ili templates zisibadilike; kila ombi linahakiki kamati.
- Tukio lisilo na mmiliki (la zamani au la msimamizi) halina vikomo, ili deploy za harusi moja ziendelee bila kulipa.
- Session ya zamani ya WhatsApp inahamishwa kwa migration 0012 (funguo -> `s1:`), bila kuscan QR upya.

## 📐 Conventions
- Naming: Kiswahili kwa models, views, urls, commands na env (`wageni`, `kumbusha`, `WA_KIKOMO_SAA`).
- Mtindo wa code: comments na maandishi ya UI kwa Kiswahili; tests `michango/tests*.py`, `whatsapp-worker/test/`.
- Lugha ya UI: Kiswahili.
- Git workflow: branch → PR kwenda `main` → mmiliki anaunganisha; usipush main moja kwa moja.
- Epuka: kutuma kwa namba isiyo kwenye WhatsApp; kuondoa kinga za `kinga.js`; link ndani ya jumbe; pesa za michango kupitia akaunti ya JamiiTek.

## ✅ Hali ilivyo sasa
Imekamilika:
- Wageni (CSV, tafuta, chuja, PDF), kadi, michango + ahadi/salio, dashibodi, vikumbusho, shukrani, WhatsApp kwa Baileys au Cloud API, Kiwanda cha Kadi (browser)
- Wateja wengi (Awamu 1, PR #1): usajili kwa simu, matukio mengi kwa kila mtumiaji, kamati (mwenyekiti / mweka hazina / mtazamaji), vifurushi (Admin > Vifurushi), rasimu = wageni 10 bila WhatsApp, malipo ya kifurushi kwa Pesapal (IPN inahakiki kiasi, sarafu na merchant reference), matukio yaliyoisha yanafungwa na cron, worker ya namba nyingi
- Bei za vifurushi kwenye migration ni za muda (kadi 20k / michango 60k / kamati plus 150k); mmiliki aziweke admin
Inaendelea:
- Postgres: ukiandika mstari kwa id ya moja kwa moja (kama `wa_hali` id=1), sogeza sequence kwa `models.sogeza_sequences()`; vinginevyo INSERT inayofuata inapata id ile ile (dashibodi ya tukio jipya ilirudisha 500 Jan 2 2027; migration 0013 imerekebisha).
- GitGuardian inaripoti "Username Password" kwenye `michango/tests_wateja.py` (fixture ya test, nenosiri linatengenezwa kila test; si siri halisi); kuiweka "false positive" ni uamuzi wa mmiliki

## 🐛 Bugs zinazojulikana
- Test 1 ya Django inahitaji `boto3` (haiko kwenye `requirements.txt` ila django-storages[s3] inaileta kwenye Render) — haijathibitishwa kama inafeli Render.
- Tests za `mtumaji` za Node (zinahitaji Postgres + npm packages) hazijaendeshwa.

## 🎯 Hatua zinazofuata (kwa kipaumbele)
1. Mmiliki: bei za vifurushi, subdomain (pendekezo: michango.jamiitek.co.tz), Render account + Supabase mpya (region moja), funguo za Pesapal (sandbox kwanza).
2. Kuunganisha na Manage: `GET /api/admin/summary/` (`{"service":"michango"}`, header `X-Admin-Key`) + SSO receiver kama Studio, kisha `'michango'` kwenye `SERVICES` za JamiiTek (`apps/services_admin.py`, `apps/services_sso.py`).
3. UI ya kuongeza wanakamati, maandishi ya ujumbe kwa kila aina ya shughuli, landing page kwenye jamiitek.com.
4. Kuthibitisha kama akaunti moja ya Pesapal inaweza kuwa na IPN tofauti kwa huduma hii.

Ilisasishwa mwisho: 2027-01-02
