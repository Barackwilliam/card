// Kikao: namba moja ya WhatsApp (ya tukio moja) na foleni yake.
//
// Kila kikao kina socket yake ya Baileys, funguo zake kwenye wa_auth (kiambishi s<id>:),
// mstari wake wa wa_hali na Mtumaji wake. Kwa hiyo vikomo, kinga na kusimamishwa kwa
// namba moja haviathiri namba za kamati nyingine.
import makeWASocket, {
  Browsers,
  DisconnectReason,
  fetchLatestBaileysVersion,
  makeCacheableSignalKeyStore,
} from '@whiskeysockets/baileys';
import pino from 'pino';

import { futaSession, usePostgresAuthState } from './auth.js';
import { hifadhi } from './db.js';
import { chambuaKikomo, chambuaTimelock, nambaKutokaJid, niOmbiLaKujitoa, sleep } from './kinga.js';
import { Mtumaji } from './mtumaji.js';

const baileysLog = pino({ level: 'warn' });

export class Kikao {
  constructor({ pool, kikao, cfg, log }) {
    this.pool = pool;
    this.cfg = cfg;
    this.db = hifadhi(pool, kikao);
    this.id = this.db.id;
    this.log = log.child({ kikao: this.id, tukio: kikao.harusiId });
    this.mtumaji = new Mtumaji({ db: this.db, cfg, log: this.log });
    this.sock = null;
    this.kuzima = false;
    this.inaanzaUpya = false; // tunabadilisha namba: close handler isiunganishe yenyewe
    this.majaribioYaKuunganisha = 0;
    this.hali = 'haijaanza';
    // Namba ya pairing kutoka env inatumika kwa mfumo wa zamani (kikao 1) tu
    this.pairingNamba = this.id === 1 ? cfg.pairingNamba : '';
    this.vipima = [];
  }

  async anza() {
    await this.db.wekaHali({ hali: 'inaunganisha', taarifa: 'Worker imeanza' });
    this.db.pigo().catch(() => {});
    this.vipima.push(setInterval(() => this.db.pigo().catch(() => {}), 30000));
    this.vipima.push(setInterval(() => this.kaguaKikomo(), 20 * 60 * 1000));
    // Kamati ikibofya "Unganisha namba nyingine" kwenye mfumo
    this.vipima.push(
      setInterval(async () => {
        if (this.inaanzaUpya || this.kuzima) return;
        try {
          const h = await this.db.soma();
          if (h.anza_upya) await this.anzaUpya(h.pairing_namba);
        } catch (e) {
          this.log.error(e, 'Kuanza upya kumeshindwa');
        }
      }, 5000),
    );
    const h = await this.db.soma();
    if (h.anza_upya) await this.anzaUpya(h.pairing_namba);
    else await this.unganisha();
    this.zunguka();
  }

  async simama(sababu = 'Namba imezimwa') {
    if (this.kuzima) return;
    this.kuzima = true;
    for (const t of this.vipima) clearInterval(t);
    this.zimaSocket(); // si logout: session ibaki
    await this.db.wekaHali({ hali: 'haijaanza', taarifa: sababu }).catch(() => {});
    this.log.info({ sababu }, 'Kikao kimesimamishwa');
  }

  // ---------- Kikomo cha WhatsApp ----------
  async kaguaKikomo() {
    const { sock, db, log } = this;
    if (!sock || this.hali !== 'imeunganishwa') return;
    try {
      const k = chambuaKikomo(await sock.fetchNewChatMessageCap());
      await db.wekaHali({ kikomo_cha_whatsapp: k.muhtasari || 'hakuna onyo' });
      if (k.simama) {
        log.warn(k.sababu);
        await db.simamisha(k.mpaka, k.sababu);
      }
    } catch (e) {
      log.debug({ err: e?.message }, 'Kikomo hakikupatikana (si akaunti zote zinakionyesha)');
    }
    try {
      const t = chambuaTimelock(await sock.fetchAccountReachoutTimelock());
      if (t.simama) {
        log.warn(t.sababu);
        await db.simamisha(t.mpaka, t.sababu);
      }
    } catch (e) {
      log.debug({ err: e?.message }, 'Timelock haikupatikana');
    }
  }

  // ---------- Muunganisho ----------
  zimaSocket() {
    // Ondoa listeners zote kwanza: socket ya zamani isiandike tena session (creds.update) baada ya kufutwa
    try {
      for (const e of ['creds.update', 'connection.update', 'messages.update', 'messages.upsert', 'message-capping.update']) {
        this.sock?.ev?.removeAllListeners(e);
      }
    } catch {}
    try {
      this.sock?.end(undefined);
    } catch {}
    this.mtumaji.wekaSocket(null, false);
  }

  async anzaUpya(namba) {
    this.inaanzaUpya = true;
    try {
      this.log.info({ pairing: Boolean(namba) }, 'Inaondoa namba ya zamani na kuanza upya');
      this.zimaSocket();
      await futaSession(this.pool, this.db.kiambishi);
      this.pairingNamba = (namba || '').replace(/\D/g, '');
      this.hali = 'inaunganisha';
      await this.db.wekaHali({ hali: this.hali, qr: '', namba: '', taarifa: 'Inaandaa muunganisho mpya' });
      await this.db.kamilishaAnzaUpya();
      this.majaribioYaKuunganisha = 0;
      await sleep(1500);
      if (!this.kuzima) await this.unganisha();
    } finally {
      this.inaanzaUpya = false;
    }
  }

  async unganisha() {
    const { db, log, mtumaji } = this;
    const auth = await usePostgresAuthState(this.pool, db.kiambishi);
    let version;
    try {
      ({ version } = await fetchLatestBaileysVersion());
    } catch {
      version = undefined; // Baileys itatumia toleo lake
    }
    let codeImeombwa = false;

    const sock = makeWASocket({
      version,
      auth: { creds: auth.state.creds, keys: makeCacheableSignalKeyStore(auth.state.keys, baileysLog) },
      logger: baileysLog,
      browser: Browsers.ubuntu('Chrome'),
      markOnlineOnConnect: false, // simu iendelee kupata notifications kama kawaida
      // Historia kamili haihitajiki, lakini usawazishaji wa mwanzo usizimwe: Baileys
      // inauhitaji kupata "LID mappings", vinginevyo session inayumba.
      syncFullHistory: false,
      generateHighQualityLinkPreview: false,
      getMessage: async (key) => mtumaji.zilizotumwa.get(key.id),
    });
    this.sock = sock;
    mtumaji.wekaSocket(sock, false);

    sock.ev.on('creds.update', auth.saveCreds);

    sock.ev.on('connection.update', async (u) => {
      try {
        if (u.qr) {
          if (this.pairingNamba && !auth.state.creds.registered) {
            if (!codeImeombwa) {
              codeImeombwa = true;
              const code = await sock.requestPairingCode(this.pairingNamba);
              this.hali = 'inasubiri_qr';
              await db.wekaHali({ hali: this.hali, qr: `CODE:${code}`, taarifa: 'Andika code hii kwenye simu' });
            }
          } else {
            this.hali = 'inasubiri_qr';
            await db.wekaHali({ hali: this.hali, qr: u.qr, taarifa: 'Scan QR kwa simu yenye namba ya kutuma' });
          }
        }
        if (u.connection === 'connecting' && this.hali !== 'inasubiri_qr') {
          this.hali = 'inaunganisha';
          await db.wekaHali({ hali: this.hali });
        }
        if (u.connection === 'open') {
          this.majaribioYaKuunganisha = 0;
          this.hali = 'imeunganishwa';
          mtumaji.wekaSocket(sock, true);
          const namba = (sock.user?.id || '').split(':')[0].split('@')[0];
          await db.wekaHali({ hali: this.hali, qr: '', namba: namba ? `+${namba}` : '', taarifa: 'Imeunganishwa' });
          log.info({ namba }, 'WhatsApp imeunganishwa');
          setTimeout(() => this.kaguaKikomo(), 20000);
        }
        if (u.connection === 'close') {
          mtumaji.wekaSocket(sock, false);
          const code = u.lastDisconnect?.error?.output?.statusCode;
          log.warn({ code }, 'Muunganisho umefungwa');
          if (this.kuzima || this.inaanzaUpya || this.sock !== sock) return;
          if (code === DisconnectReason.loggedOut) {
            this.hali = 'imeondolewa';
            await auth.futa();
            await db.wekaHali({ hali: this.hali, qr: '', namba: '', taarifa: 'Kifaa kiliondolewa kwenye simu. Scan QR mpya.' });
            await sleep(5000);
          } else if (code === DisconnectReason.connectionReplaced) {
            await db.wekaHali({ taarifa: 'Session imefunguliwa mahali pengine. Nasubiri dakika 2.' });
            await sleep(120000);
          } else {
            this.majaribioYaKuunganisha += 1;
            const subiri = Math.min(2000 * 2 ** this.majaribioYaKuunganisha, 120000);
            await db.wekaHali({ taarifa: `Inaunganisha upya baada ya sekunde ${Math.round(subiri / 1000)} (code ${code ?? '?'})` });
            await sleep(subiri);
          }
          if (!this.kuzima && !this.inaanzaUpya && this.sock === sock) {
            this.zimaSocket();
            this.unganisha().catch((e) => log.error(e, 'Kuunganisha upya kumeshindwa'));
          }
        }
      } catch (e) {
        log.error(e, 'Kosa kwenye connection.update');
      }
    });

    // Risiti: imefika / imesomwa
    sock.ev.on('messages.update', async (updates) => {
      for (const { key, update } of updates) {
        if (!key?.fromMe || update?.status == null) continue;
        const hali = update.status >= 4 ? 'umesomwa' : update.status === 3 ? 'umefika' : null;
        if (hali) await db.risiti(key.id, hali).catch((e) => log.warn(e, 'Risiti haikuhifadhiwa'));
      }
    });

    // Majibu: anayejibu ACHA hatumiwi tena
    sock.ev.on('messages.upsert', async ({ messages, type }) => {
      if (type !== 'notify') return;
      for (const m of messages) {
        if (m.key?.fromMe) continue;
        const text = m.message?.conversation || m.message?.extendedTextMessage?.text || '';
        if (!niOmbiLaKujitoa(text)) continue;
        let namba = nambaKutokaJid(m.key.remoteJid, m.key.remoteJidAlt, m.key.senderPn, m.key.participantAlt);
        if (!namba && m.key.remoteJid?.endsWith('@lid')) {
          const pn = await sock.signalRepository?.lidMapping?.getPNForLID?.(m.key.remoteJid).catch(() => null);
          namba = nambaKutokaJid(pn);
        }
        if (!namba) continue;
        const n = await db.jitoa(namba);
        log.info({ n }, 'Mgeni ameomba kusitisha ujumbe');
        if (n > 0) {
          await sleep(3000 + Math.random() * 4000);
          await sock
            .sendMessage(m.key.remoteJid, { text: 'Sawa, hutapokea vikumbusho zaidi kuhusu michango. Asante sana.' })
            .catch(() => {});
        }
      }
    });

    sock.ev.on('message-capping.update', async (info) => {
      const k = chambuaKikomo(info);
      await db.wekaHali({ kikomo_cha_whatsapp: k.muhtasari || 'hakuna onyo' }).catch(() => {});
      if (k.simama) await db.simamisha(k.mpaka, k.sababu).catch(() => {});
    });
  }

  // ---------- Mzunguko wa kutuma ----------
  async zunguka() {
    while (!this.kuzima) {
      let subiri = 15000;
      try {
        ({ subiri } = await this.mtumaji.hatua());
      } catch (e) {
        this.log.error(e, 'Kosa kwenye mzunguko wa kutuma');
        subiri = 30000;
      }
      await sleep(subiri);
    }
  }
}
