// Worker ya WhatsApp (Baileys) kwa mfumo wa michango: namba nyingi, kamati nyingi.
//
// - Kila tukio lina namba yake (mstari wake wa wa_hali). Worker inafungua socket kwa
//   kila namba ambayo kamati imeiunganisha (inahitajika) na tukio liko hai, na inaifunga
//   tukio likiisha au namba ikizimwa.
// - Session ya kila namba iko Postgres (wa_auth, kiambishi s<id>:), QR na hali viko wa_hali.
// - Jumbe zinachukuliwa kutoka foleni ya tukio husika na kutumwa polepole kwa kinga zote
//   zilizo kwenye kinga.js / mtumaji.js, kwa kila namba peke yake.
// - Kufuli (advisory lock) linahakikisha worker moja tu inaendesha vikao kwa wakati mmoja.
import http from 'node:http';

import pino from 'pino';

import { config as cfg } from './config.js';
import { tengenezaPool, vikaoVinavyohitajika } from './db.js';
import { sleep } from './kinga.js';
import { Kikao } from './kikao.js';

const log = pino({ level: cfg.logLevel });

if (!cfg.databaseUrl) {
  log.fatal('Weka DATABASE_URL (ileile ya mfumo wa Django).');
  process.exit(1);
}

const pool = tengenezaPool(cfg);
const vikao = new Map(); // id -> Kikao
let kuzima = false;

async function pataKufuli() {
  const client = await pool.connect();
  for (;;) {
    const r = await client.query('SELECT pg_try_advisory_lock(8248001) AS ok');
    if (r.rows[0].ok) {
      log.info('Kufuli limepatikana; worker hii ndiyo itakayotuma.');
      return client;
    }
    log.info('Worker nyingine inaendesha vikao. Nasubiri...');
    await sleep(15000);
  }
}

/** Linganisha vikao vilivyo hewani na vinavyohitajika kwenye database. */
async function panga() {
  const vinavyohitajika = await vikaoVinavyohitajika(pool, cfg.vikaoMax);
  const ids = new Set(vinavyohitajika.map((k) => k.id));
  for (const [id, k] of vikao) {
    if (!ids.has(id)) {
      vikao.delete(id);
      await k.simama('Namba imezimwa au muda wa tukio umeisha');
    }
  }
  for (const kikao of vinavyohitajika) {
    if (vikao.has(kikao.id)) continue;
    const k = new Kikao({ pool, kikao, cfg, log });
    vikao.set(kikao.id, k);
    log.info({ kikao: kikao.id, tukio: kikao.harusiId }, 'Kikao kipya kinaanza');
    k.anza().catch((e) => log.error(e, 'Kikao kimeshindwa kuanza'));
  }
}

function anzishaHealth() {
  if (!cfg.port) return;
  http
    .createServer((req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ vikao: [...vikao.values()].map((k) => ({ id: k.id, hali: k.hali })) }));
    })
    .listen(cfg.port, () => log.info({ port: cfg.port }, 'Health check iko hewani'));
}

async function main() {
  anzishaHealth();
  const kufuli = await pataKufuli();
  await panga();
  (async () => {
    while (!kuzima) {
      await sleep(cfg.kaguaVikaoSekunde * 1000);
      await panga().catch((e) => log.error(e, 'Kupanga vikao kumeshindwa'));
    }
  })();

  const zima = async (sig) => {
    if (kuzima) return;
    kuzima = true;
    log.info({ sig }, 'Inazima kwa usalama');
    await Promise.all([...vikao.values()].map((k) => k.simama('Worker imezimwa')));
    kufuli.release();
    await pool.end().catch(() => {});
    process.exit(0);
  };
  process.on('SIGTERM', () => zima('SIGTERM'));
  process.on('SIGINT', () => zima('SIGINT'));
}

main().catch((e) => {
  log.fatal(e, 'Worker imeshindwa kuanza');
  process.exit(1);
});
