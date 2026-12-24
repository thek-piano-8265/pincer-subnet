// The checker, a third time: exact integer arithmetic in the browser. No network, no libraries.
// Multipliers are whole numbers of 1/2^20, so everything is kept as BigInt scaled by 2^20.
(function (root) {
  const S = 1n << 20n;
  class Rejected extends Error {}
  const need = (ok, why) => { if (!ok) throw new Rejected(why); };

  function checkSolution(p, x) {
    need(x.length === p.c.length && x.every(Number.isInteger), "the plan is not a list of whole numbers");
    need(x.every((v, j) => p.lo[j] <= v && v <= p.hi[j]), "the plan uses something that is not available");
    p.rows.forEach((row, i) => need(row.reduce((s, [j, a]) => s + a * x[j], 0) >= p.rhs[i], "the plan breaks a rule"));
    return x.reduce((s, v, j) => s + v * p.c[j], 0);
  }

  function checkProof(p, proof) {
    const n = p.c.length, c = p.c.map((v) => BigInt(v) * S), rhs = p.rhs.map(BigInt);
    const rows = p.rows.map((r) => r.map(([j, a]) => [j, BigInt(a)]));
    const todo = [[p.lo.slice(), p.hi.slice()]];
    let bound = null, leaves = 0;
    for (const node of proof) {
      need(todo.length, "the proof has cases left over");
      const [l, h] = todo.pop();
      if (Array.isArray(node)) {
        const [j, k] = node;
        need(Number.isInteger(j) && j >= 0 && j < n && Number.isInteger(k) && l[j] <= k && k < h[j], "a split does not split");
        const l2 = l.slice(), h2 = h.slice();
        l2[j] = k + 1; h2[j] = k;
        todo.push([l2, h], [l, h2]);
        continue;
      }
      leaves++;
      const empty = "ray" in node, d = empty ? new Array(n).fill(0n) : c.slice();
      let value = 0n;
      for (const [i, y] of (empty ? node.ray : node.y) || []) {
        need(Number.isInteger(i) && i >= 0 && i < rows.length && Number.isSafeInteger(y) && y >= 0, "a multiplier is negative");
        const q = BigInt(y);
        value += q * rhs[i];
        for (const [j, a] of rows[i]) d[j] -= q * a;
      }
      for (let j = 0; j < n; j++) {
        if (d[j] > 0n) value += d[j] * BigInt(l[j]);
        else if (d[j] < 0n) value += d[j] * BigInt(h[j]);
      }
      if (empty) need(value > 0n, "a case is called impossible without proof");
      else {
        const up = value >= 0n ? (value + S - 1n) / S : -(-value / S); // costs are whole numbers: round up
        if (bound === null || up < bound) bound = up;
      }
    }
    need(!todo.length && bound !== null, "the proof does not cover every case");
    return { bound: Number(bound), leaves };
  }
  const api = { checkSolution, checkProof, Rejected };
  if (typeof module !== "undefined") module.exports = api; else root.Pincer = api;
})(this);
