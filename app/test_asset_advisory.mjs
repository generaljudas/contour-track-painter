import assert from 'node:assert/strict';
import {assetAdvisory} from './ui/asset_advisory.js';

for (const path of [
 '/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_01',
 '/Game/Foliage/GroundCover/Ribwort/SM_Ribwort_01',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01',
 '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01',
]) assert.match(assetAdvisory(path),/Previously appeared dark.*material that tested well/);
assert.equal(assetAdvisory('/Game/Foliage/GroundCover/WildGrass/SM_WildGrass05'),'');
console.log('Fixed dark grasses retain an accurate notice; unaffected assets do not.');
