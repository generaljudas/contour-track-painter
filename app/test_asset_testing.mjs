import assert from 'node:assert/strict';
import {appearanceTested,matchesTestingFilter,testingDescription} from './ui/asset_testing.js';

const confirmed='/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01Wide';
const fixed='/Game/Foliage/GroundCover/Ribwort/SM_Ribwort_01';
const batch3='/Game/Foliage/GroundCover/WillowFlower/SM_WillowFlower_04';
const hafren='/Game/Foliage/GroundCover/GreenGrass03/SM_Greengrass03';
const unknown='/Game/Foliage/GroundCover/NotYetTested/SM_Unknown';
for(const path of [confirmed,fixed,batch3,hafren]){
 assert.equal(appearanceTested(path),true);
 assert.equal(matchesTestingFilter(path,'tested'),true);
 assert.equal(matchesTestingFilter(path,'untested'),false);
 assert.equal(matchesTestingFilter(path,'all'),true);
}
assert.equal(appearanceTested(unknown),false);
assert.equal(matchesTestingFilter(unknown,'untested'),true);
assert.equal(matchesTestingFilter(unknown,'tested'),false);
assert.equal(matchesTestingFilter(unknown,'all'),true);
assert.equal(matchesTestingFilter(unknown,'invalid'),false);
assert.equal(testingDescription('all'),'Tested and untested assets will be available for usage.');
assert.equal(testingDescription('tested'),'Tested assets are assets that we have evidence of proper rendering.');
assert.equal(testingDescription('untested'),'These assets have yet to be tried. Their behavior is unpredictable; there may be bugs or visual glitches.');
console.log('Test status filters distinguish confirmed and untested assets.');
