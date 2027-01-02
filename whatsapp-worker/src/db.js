// Mawasiliano na database ya mfumo (majedwali yanatengenezwa na Django).
//
// Kila namba ya WhatsApp ni mstari mmoja wa wa_hali (kwa tukio moja). `hifadhi(pool, kikao)`
// inarudisha functions zinazogusa mstari huo na jumbe za tukio hilo tu, ili vikomo
// na kinga za namba moja visiathiri namba nyingine.
import pg from 'pg';

export function tengenezaPool(cfg) {
  return new pg.Pool({
    connectionString: cfg.databaseUrl,
    ssl: cfg.dbSsl ? { rejectUnauthorized: false } : false,
    max: 4,
    idleTimeoutMillis: 30000,
  });
}

const TZ = 'Africa/Dar_es_Salaam';

/**
 * Namba zinazotakiwa kuwa hewani: kamati imebofya "Unganisha" (inahitajika) na tukio
 * liko hai (limelipwa na muda haujaisha, au halina mmiliki: tukio la zamani/la msimamizi).
 */
export async function vikaoVinavyohitajika(pool, max) {
  const r = await pool.query(
    `SELECT w.id, w.harusi_id
     FROM wa_hali w LEFT JOIN michango_harusi h ON h.id = w.harusi_id
     WHERE w.inahitajika
       AND (h.id IS NULL OR h.mmiliki_id IS NULL
            OR (h.hali = 'imelipwa' AND (h.inaisha_tarehe IS NULL OR h.inaisha_tarehe >= (now() AT TIME ZONE '${TZ}')::date)))
     ORDER BY w.id
     LIMIT $1`,
    [max],
  );
  return r.rows.map((row) => ({ id: Number(row.id), harusiId: row.harusi_id == null ? null : Number(row.harusi_id) }));
}

/** Mgeni yeyote akijibu ACHA, hatumiwi tena na tukio lolote (namba yake si ya tukio moja). */
export async function jitoa(pool, simu) {
  const r = await pool.query('UPDATE michango_mgeni SET amejitoa = true WHERE simu = $1 AND amejitoa = false', [simu]);
  await pool.query(
    `UPDATE michango_ujumbe SET hali = 'imeghairiwa', kosa = 'Ameomba asitumiwe', updated = now()
     WHERE hali = 'kwenye_foleni' AND mgeni_id IN (SELECT id FROM michango_mgeni WHERE simu = $1)`,
    [simu],
  );
  return r.rowCount;
}

export function hifadhi(pool, kikao = { id: 1, harusiId: null }) {
  const id = Number(kikao.id);
  const harusiId = kikao.harusiId == null ? null : Number(kikao.harusiId);
  // Mstari usio na tukio (mfumo wa zamani wa harusi moja) unatuma jumbe zote.
  const chuja = harusiId == null ? 'TRUE' : 'm.harusi_id = $1';
  const chujaParams = harusiId == null ? [] : [harusiId];

  return {
    id,
    harusiId,
    kiambishi: `s${id}:`,

    async wekaHali(fields) {
      const keys = Object.keys(fields);
      if (!keys.length) return;
      const sets = keys.map((k, i) => `${k} = $${i + 2}`).join(', ');
      await pool.query(`UPDATE wa_hali SET ${sets}, updated = now() WHERE id = $1`, [id, ...keys.map((k) => fields[k])]);
    },

    async pigo() {
      await pool.query('UPDATE wa_hali SET mapigo = now() WHERE id = $1', [id]);
    },

    async soma() {
      const r = await pool.query(
        `SELECT imesitishwa, imesimamishwa_mpaka, anza_upya, pairing_namba, kikomo_siku, kikomo_saa, inahitajika
         FROM wa_hali WHERE id = $1`,
        [id],
      );
      return r.rows[0] || { imesitishwa: true, imesimamishwa_mpaka: null, anza_upya: false, pairing_namba: '', inahitajika: false };
    },

    async kamilishaAnzaUpya() {
      await pool.query('UPDATE wa_hali SET anza_upya = false, updated = now() WHERE id = $1', [id]);
    },

    async simamisha(mpaka, sababu) {
      await pool.query(
        'UPDATE wa_hali SET imesimamishwa_mpaka = $2, sababu_ya_kusimama = $3, updated = now() WHERE id = $1',
        [id, mpaka, sababu],
      );
    },

    async idadiZilizotumwa() {
      const r = await pool.query(
        `SELECT
           count(*) FILTER (WHERE u.umetumwa_at > now() - interval '1 hour') AS saa,
           count(*) FILTER (WHERE u.umetumwa_at >= (date_trunc('day', now() AT TIME ZONE '${TZ}') AT TIME ZONE '${TZ}')) AS siku
         FROM michango_ujumbe u JOIN michango_mgeni m ON m.id = u.mgeni_id
         WHERE u.umetumwa_at IS NOT NULL AND ${chuja}`,
        chujaParams,
      );
      return { saa: Number(r.rows[0].saa), siku: Number(r.rows[0].siku) };
    },

    /** Ujumbe unaofuata wa tukio hili. harakaPekee: majaribio ya haraka tu (kwa nje ya saa za kutuma). */
    async unaofuata({ harakaPekee = false } = {}) {
      const r = await pool.query(
        `SELECT u.id, u.aina, u.simu, u.maandishi, u.picha_url, u.majaribio, u.created, u.mgeni_id, u.haraka, m.amejitoa
         FROM michango_ujumbe u JOIN michango_mgeni m ON m.id = u.mgeni_id
         WHERE u.hali = 'kwenye_foleni' AND ${chuja} ${harakaPekee ? 'AND u.haraka' : ''}
         ORDER BY u.haraka DESC, CASE u.aina WHEN 'shukrani' THEN 0 WHEN 'kadi' THEN 1 ELSE 2 END, u.created
         LIMIT 1`,
        chujaParams,
      );
      return r.rows[0] || null;
    },

    async umetumwa(ujumbeId, waId, aina, mgeniId) {
      await pool.query(
        `UPDATE michango_ujumbe SET hali = 'umetumwa', wa_id = $2, kosa = '', umetumwa_at = now(), updated = now() WHERE id = $1`,
        [ujumbeId, waId || ''],
      );
      if (aina === 'kadi') {
        await pool.query('UPDATE michango_mgeni SET kadi_imetumwa = now() WHERE id = $1 AND kadi_imetumwa IS NULL', [mgeniId]);
      }
    },

    async ghairi(ujumbeId, sababu) {
      await pool.query(`UPDATE michango_ujumbe SET hali = 'imeghairiwa', kosa = $2, updated = now() WHERE id = $1`, [ujumbeId, sababu]);
    },

    async shindwa(ujumbeId, kosa) {
      await pool.query(`UPDATE michango_ujumbe SET hali = 'umeshindwa', kosa = $2, updated = now() WHERE id = $1`, [ujumbeId, kosa]);
    },

    async jaribioLimeshindwa(ujumbeId, kosa, max) {
      const r = await pool.query(
        `UPDATE michango_ujumbe SET majaribio = majaribio + 1, kosa = $2, updated = now(),
           hali = CASE WHEN majaribio + 1 >= $3 THEN 'umeshindwa' ELSE hali END
         WHERE id = $1 RETURNING hali`,
        [ujumbeId, kosa.slice(0, 500), max],
      );
      return r.rows[0]?.hali;
    },

    async risiti(waId, hali) {
      // Usishushe hali (mfano kutoka "umesomwa" kurudi "umefika")
      const ruhusiwa = hali === 'umesomwa' ? ['umetumwa', 'umefika'] : ['umetumwa'];
      await pool.query(
        'UPDATE michango_ujumbe SET hali = $1, updated = now() WHERE wa_id = $2 AND hali = ANY($3)',
        [hali, waId, ruhusiwa],
      );
    },

    jitoa: (simu) => jitoa(pool, simu),

    async foleni() {
      const r = await pool.query(
        `SELECT count(*) AS n FROM michango_ujumbe u JOIN michango_mgeni m ON m.id = u.mgeni_id
         WHERE u.hali = 'kwenye_foleni' AND ${chuja}`,
        chujaParams,
      );
      return Number(r.rows[0].n);
    },
  };
}
