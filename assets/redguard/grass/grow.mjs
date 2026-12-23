/**
 * Grows the plants plants.json names with ProcThreeTree (MIT) and writes each as raw arrays for build.py.
 *
 *   node grow.mjs <out folder>
 *
 * <key>.json: name, texture size, mip byte lengths, positions (meters, Y up), normals, uvs, triangle indices, linear vertex colors.
 * <key>.rgba: every mip level of the leaf atlas, largest first (the generator keeps thin blades' coverage).
 */
import fs from 'node:fs';
import path from 'node:path';
import { createTree, findSpecies } from 'threejs-tree-gen';

const out = process.argv[2];
const plants = JSON.parse(fs.readFileSync(new URL('./plants.json', import.meta.url), 'utf8')).plants;
const known = new Set(findSpecies({}).map((s) => s.name));
fs.mkdirSync(out, { recursive: true });

for (const [key, plant] of Object.entries(plants)) {
  if (!known.has(plant.species)) throw new Error(`the generator has no species "${plant.species}"`);
  const tree = createTree({ species: plant.species, seed: plant.seed, resolution: 512 });
  const { attributes, index } = tree.children[1].geometry;
  const map = tree.maps.leaf.albedo;
  const mips = map.mipmaps?.length ? map.mipmaps.map((m) => m.data) : [map.image.data];
  fs.writeFileSync(path.join(out, `${key}.rgba`), Buffer.concat(mips.map((m) => Buffer.from(m))));
  fs.writeFileSync(path.join(out, `${key}.json`), JSON.stringify({
    species: plant.species, size: map.image.width, mips: mips.map((m) => m.length),
    points: [...attributes.position.array], normals: [...attributes.normal.array], uvs: [...attributes.uv.array],
    triangles: [...index.array], colors: [...attributes.color.array],
  }));
  console.log(`${key}: ${plant.species}, ${index.count / 3} triangles, ${mips.length} mips`);
}
