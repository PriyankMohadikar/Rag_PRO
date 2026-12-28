import { expect, it } from 'vitest'
import { readEvents } from './sse'

it('reassembles events split across network chunks, and skips keep-alive comments', async () => {
  const parts = ['data: {"a', '":1}\n', '\n: ping\n\ndata: {"a":2}\r\n\r', '\ndata: {"a":"é"}\n\n']
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      for (const p of parts) c.enqueue(new TextEncoder().encode(p))
      c.close()
    },
  })
  const seen: unknown[] = []
  for await (const e of readEvents(body)) seen.push(e)
  expect(seen).toEqual([{ a: 1 }, { a: 2 }, { a: 'é' }])
})
