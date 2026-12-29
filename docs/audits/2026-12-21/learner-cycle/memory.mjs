// Only accept queries from the local synthetic fixture driver. No network listener or data directory.
import { createInterface } from 'node:readline'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'

const { PGlite } = createRequire(resolve(process.argv[2], 'package.json'))('@electric-sql/pglite')
const db = new PGlite()
try {
    for await (const line of createInterface({ input: process.stdin })) {
        const { sql, values } = JSON.parse(line)
        try {
            const result = await db.query(sql, values)
            console.log(JSON.stringify({ rows: result.rows, count: result.affectedRows }))
        } catch (error) {
            console.log(JSON.stringify({ error: error.message, code: error.code }))
        }
    }
} finally {
    await db.close()
}
