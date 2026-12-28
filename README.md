# ms-smart-iot-devices

Ghar ke smart devices ko apne software se, local Wi-Fi pe control karne ka system (bina vendor cloud ke).

**Status:** device jodna, naam dena, ON/OFF, safety timers, ON/OFF cycle, history, login aur PWA ban gaye hain.
Time window aur daily schedule (M3 ka baaki hissa), MCP (M5) aur NAS deploy (M6) abhi nahi bane.

## Chalana

```bash
cp .env.example .env      # sirf pehli baar; agar .env pehle se hai to skip
docker compose up -d --build
```

`.env` mein `APP_ENV`, `API_TOKEN` (`openssl rand -hex 32`), `ADMIN_PASSWORD` aur `LAN_SUBNET` bharo.

- Isi computer par: http://localhost:3100
- Phone par (same Wi-Fi): http://COMPUTER-KA-IP:3100
- Login: `.env` ke `ADMIN_USERNAME` aur `ADMIN_PASSWORD`. Password badalne par sab devices logout ho jaate hain.

**Phone par app install:** Chrome asli PWA install sirf HTTPS (ya localhost) par deta hai. `http://192...` par
"Add to Home screen" sirf shortcut banata hai. HTTPS Tailscale ke saath aayega (M6).

## Naya switch jodna

1. Switch ko Smart Life app mein jodo, isi Wi-Fi par.
2. Tuya project (platform.tuya.com, data center **India**) mein Smart Life account link ho aur switch dikhe.
3. Dashboard mein **Add device** kholo. Tuya project ke Overview page se Access ID aur Access Secret paste karo.
4. Switch mil jaye to naam do aur batao uspar kya laga hai. Heater, Geyser aur Router/UPS ke safety rules isi se lagte hain.

Access Secret save nahi hota. Local Key `data/device-keys.json` mein rehti hai (git-ignored, share mat karna).
Router mein switch ka IP **reserve** kar do. IP badal jaye ya switch re-pair ho, to Add device dobara chalao aur
"Connection update karo" dabao; naam aur history bani rahegi.

## Switch doosre ghar mein ho (Tuya cloud)

Server switch se pehle ghar ke Wi-Fi par baat karta hai. Switch kisi doosre ghar ke Wi-Fi par ho, to wo
Tuya cloud (internet) se baat karta hai. Iske liye:

1. Smart Life app mein switch ko us ghar ke **2.4 GHz Wi-Fi** se jodo. Sirf Bluetooth se juda switch
   (phone ka Bluetooth band karte hi gayab ho jaye) kisi server se nahi chalega.
2. iot.tuya.com par apne Cloud project (data centre: India) ka **Access ID** aur **Access Secret** lo.
3. Dashboard → device ka **Edit** page → "Doosre ghar se control" mein dono daal kar save karo.
   (Ya `.env` / Portainer mein `TUYA_ACCESS_ID` aur `TUYA_ACCESS_SECRET`.)

Home page par device ke saath "Internet se" likha aayega. Tuya ka free trial lagbhag 26,000 calls/mahina
deta hai; Edit page par is mahine ki ginti dikhti hai. Trial khatam ho to iot.tuya.com par badhwa lo.

## Local ya live

`.env` mein `APP_ENV` batata hai ki ye kaun sa server hai:

- `APP_ENV=live`: ghar chalane wala server (NAS). Hamesha asli switch, koi mode button nahi.
- `APP_ENV=local`: apna computer (development). Har start par **simulator** se shuru hota hai, taaki asli switch
  ko galti se na chhede. Dashboard ke upar ke button se asli switch par ja sakte ho; restart par phir simulator.
  Jab NAS chal raha ho, local ko asli switch par mat le jao: do server ek switch par ladte hain.

Simulator aur asli switch ka data alag files mein rehta hai (`data/iot-sim.db`, `data/iot.db`).

## Simulator (bina device ke, alag port par)

Asli system ke saath-saath alag port par chalta hai, login `admin` / `sim-test`:

```bash
DRIVER=sim ENGINE_PORT=8101 WEB_PORT=3101 ADMIN_PASSWORD=sim-test docker compose -p iot-sim up -d --build
docker compose -p iot-sim stop
```

## Tests

```bash
docker run --rm -v "$PWD/services/engine":/src:ro python:3.12-slim \
  sh -c 'cp -r /src /tmp/e && cd /tmp/e && pip install -q ".[dev]" && pytest -q && ruff check .'
```

## Portainer se deploy (Git repository)

Stacks > Add stack > Repository. Compose path `docker-compose.yml`, reference `refs/heads/main`.
`.env` git mein nahi hota, isliye **Environment variables** mein ye khud bharo:

| Naam | Value |
|---|---|
| `APP_ENV` | `live` |
| `API_TOKEN` | `openssl rand -hex 32` ka output |
| `ADMIN_PASSWORD` | dashboard ka password |
| `LAN_SUBNET` | ghar ka network, jaise `192.168.1.0/24` |
| `DATA_PATH` | NAS ka pakka folder, jaise `/srv/iot/data`. Iske bina stack dobara banane par data kho sakta hai |

Ek switch ko ek hi server chalaye: NAS wala chalu ho to doosre computer wala band karo.

## Update

```bash
docker compose up -d --build
```

## Version

Dashboard ke upar `Smart Home` ke saath version dikhta hai (jaise `v0.5.0`). Home page ke sabse neeche
version aur web/engine ka build time hai: deploy ke baad ye time badla, matlab naya code chal raha hai.

- Phone par purana page khula ho aur naya deploy aa jaye, to neeche **"Naya version aa gaya, reload karo"** button aata hai.
- Web aur engine ka version alag ho, to peeli chetavni aati hai: poora stack dobara deploy karo.
- `curl http://localhost:8100/api/health` bhi `version` aur `built_at` batata hai.

Naya version banane ke liye (dono jagah ek saath badalta hai):

```bash
scripts/set-version.sh 0.6.0
```

Phir `docs/CHANGELOG.md` mein us version ki line likho, commit, push aur redeploy karo.
Number ka matlab: `MAJOR.MINOR.PATCH`. Chhota fix: patch (0.5.1). Naya feature: minor (0.6.0).

NAS deploy aur Tailscale M6 mein aayega.
