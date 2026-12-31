// Session ya Baileys ndani ya Postgres (jedwali wa_auth), badala ya mafaili.
// Hii ina maana session haipotei server ikizimwa au ku-deploy upya, hivyo
// hakuna haja ya kuscan QR tena na tena (kuunganisha mara nyingi ni dalili mbaya).
//
// Namba nyingi zinakaa kwenye jedwali moja: kila funguo inaanza na kiambishi
// cha session yake, mfano "s12:creds" (12 = id ya mstari wa wa_hali).
import { BufferJSON, initAuthCreds, proto } from '@whiskeysockets/baileys';

export async function usePostgresAuthState(pool, kiambishi) {
  if (!/^s\d+:$/.test(kiambishi || '')) throw new Error(`Kiambishi cha session si sahihi: ${kiambishi}`);
  const k = (jina) => `${kiambishi}${jina}`;
  const soma = async (jina) => {
    const r = await pool.query('SELECT data FROM wa_auth WHERE jina = $1', [k(jina)]);
    return r.rows[0] ? JSON.parse(r.rows[0].data, BufferJSON.reviver) : null;
  };
  const andika = async (client, jina, value) => {
    await client.query(
      'INSERT INTO wa_auth (jina, data) VALUES ($1, $2) ON CONFLICT (jina) DO UPDATE SET data = EXCLUDED.data',
      [k(jina), JSON.stringify(value, BufferJSON.replacer)],
    );
  };

  const creds = (await soma('creds')) || initAuthCreds();

  return {
    state: {
      creds,
      keys: {
        get: async (type, ids) => {
          const majina = ids.map((id) => k(`${type}-${id}`));
          const r = await pool.query('SELECT jina, data FROM wa_auth WHERE jina = ANY($1)', [majina]);
          const map = new Map(r.rows.map((row) => [row.jina, row.data]));
          const data = {};
          for (const id of ids) {
            const raw = map.get(k(`${type}-${id}`));
            let value = raw ? JSON.parse(raw, BufferJSON.reviver) : null;
            if (type === 'app-state-sync-key' && value) {
              value = proto.Message.AppStateSyncKeyData.fromObject(value);
            }
            data[id] = value;
          }
          return data;
        },
        set: async (data) => {
          const client = await pool.connect();
          try {
            await client.query('BEGIN');
            for (const category in data) {
              for (const id in data[category]) {
                const value = data[category][id];
                const jina = `${category}-${id}`;
                if (value) await andika(client, jina, value);
                else await client.query('DELETE FROM wa_auth WHERE jina = $1', [k(jina)]);
              }
            }
            await client.query('COMMIT');
          } catch (e) {
            await client.query('ROLLBACK').catch(() => {});
            throw e;
          } finally {
            client.release();
          }
        },
      },
    },
    saveCreds: async () => andika(pool, 'creds', creds),
    /** Futa session hii tu (baada ya kifaa kuondolewa kwenye simu). Namba nyingine zinabaki. */
    futa: async () => futaSession(pool, kiambishi),
  };
}

/** Futa funguo zote za session moja. LIKE inatumia kiambishi kilichohakikiwa (s<namba>:). */
export async function futaSession(pool, kiambishi) {
  if (!/^s\d+:$/.test(kiambishi || '')) throw new Error(`Kiambishi cha session si sahihi: ${kiambishi}`);
  return pool.query("DELETE FROM wa_auth WHERE jina LIKE $1", [`${kiambishi}%`]);
}
