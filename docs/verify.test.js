// node docs/verify.test.js   the browser checker against the packaged example, honest and tampered
const assert = require("assert"), fs = require("fs"), path = require("path");
const { checkSolution, checkProof, Rejected } = require("./verify.js");
const d = JSON.parse(fs.readFileSync(path.join(__dirname, "../examples/night_rota.answer.json"), "utf8"));
const copy = (o) => JSON.parse(JSON.stringify(o));

const cost = checkSolution(d.problem, d.solution), t = Date.now(), r = checkProof(d.problem, d.proof);
assert.strictEqual(cost, r.bound);
console.log(`cost ${cost}, bound ${r.bound}, ${r.leaves} leaves, ${Date.now() - t} ms`);

assert.throws(() => checkProof(d.problem, d.proof.slice(0, -1)), Rejected);
assert.throws(() => checkProof(d.problem, [...d.proof, d.proof[d.proof.length - 1]]), Rejected);
const fewer = copy(d.solution); fewer[fewer.indexOf(1)] = 0;
assert.throws(() => checkSolution(d.problem, fewer), Rejected);
const neg = copy(d.proof), leaf = neg.find((n) => n.y && n.y.length); leaf.y[0][1] = -leaf.y[0][1];
assert.throws(() => checkProof(d.problem, neg), Rejected);
// Scaling multipliers never proves more than the truth: any multipliers give a valid, usually weaker, bound.
for (const f of [0.5, 0.9, 1.1, 2]) {
  const m = copy(d.proof);
  m.forEach((n) => { if (n.y) n.y = n.y.map(([i, y]) => [i, Math.floor(y * f)]); });
  assert.ok(checkProof(d.problem, m).bound <= cost);
}
console.log("ok");
