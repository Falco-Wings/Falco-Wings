import fs from 'fs';
import {feature, mesh} from 'topojson-client';
const t = JSON.parse(fs.readFileSync('node_modules/world-atlas/countries-10m.json'));
const land = feature(t, t.objects.land);
const borders = mesh(t, t.objects.countries, (a,b)=>a!==b);
fs.writeFileSync('land.json', JSON.stringify(land));
fs.writeFileSync('borders.json', JSON.stringify(borders));
