const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
const vm = require('node:vm');
const http = require('node:http');
const compiled = {};
vm.runInNewContext(
  ts.transpileModule(fs.readFileSync('src/app/studio-sdk.ts', 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
  { exports: compiled, fetch, Error, setInterval, clearInterval },
);
(async () => {
  let received;
  const server = http.createServer(async (req, res) => {
    let body = '';
    for await (const chunk of req) body += chunk;
    received = { url: req.url, body: body ? JSON.parse(body) : null };
    res.setHeader('Content-Type', 'application/json');
    if (req.url.includes('conflict')) {
      res.statusCode = 409;
      res.end(JSON.stringify({ error: 'Revision conflict' }));
      return;
    }
    res.end(JSON.stringify({ id: 'p', revision: 4, semantic_hash: 'hash', cursor: 9 }));
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  try {
    const client = new compiled.StudioClient(
      fetch,
      'http://127.0.0.1:' + server.address().port + '/api/',
    );
    const current = await client.snapshot('p');
    assert.equal(current.revision, 4);
    await client.command(current, 'RenameProject', { name: 'Actual HTTP' });
    assert.deepEqual(received.body, {
      expected_revision: 4,
      command: 'RenameProject',
      arguments: { name: 'Actual HTTP' },
    });
    await client.events('p', 8);
    assert.equal(received.url, '/api/engineering/projects/p/events?after=8');
    assert.equal(client.stale({ semantic_hash: 'hash' }, current), false);
    assert.equal(client.stale({ semantic_hash: 'old' }, current), true);
    await assert.rejects(
      client.command({ ...current, id: 'conflict' }, 'RenameProject', {}),
      (error) => error.status === 409 && error.message === 'Revision conflict',
    );
    await client.snapshot('id/with space');
    assert.equal(received.url, '/api/engineering/projects/id%2Fwith%20space');
    let changed = 0,
      watched = { ...current, revision: 0 };
    const stop = client.watch(
      () => watched,
      () => false,
      () => changed++,
      () => {},
      10,
    );
    await new Promise((resolve) => setTimeout(resolve, 80));
    assert.ok(changed > 0);
    stop();
    await new Promise((resolve) => setTimeout(resolve, 30));
    const previous = changed;
    await new Promise((resolve) => setTimeout(resolve, 40));
    assert.equal(changed, previous);
    let release;
    const delayed = new compiled.StudioClient(() => new Promise((resolve) => (release = resolve)));
    const cancel = delayed.watch(
      () => watched,
      () => false,
      () => {
        throw new Error('Disposed subscription fired');
      },
      () => {},
      5,
    );
    await new Promise((resolve) => setTimeout(resolve, 20));
    cancel();
    release({ ok: true, json: async () => ({ revision: 99, cursor: 2 }) });
    await new Promise((resolve) => setTimeout(resolve, 20));
    console.log('Studio SDK HTTP/revision/conflict/provenance checks passed');
  } finally {
    server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
