import {HAFREN_TESTED_ASSETS} from './hafren_tested.js';
// Appearance confirmed by the owner's in-game tests on LiDAR stages.
// These results do not imply every environment, slope, or performance case was tested.
const tested = new Set([
 // Original grass material test, including the visible desk marker.
 '/Game/Foliage/GroundCover/DryGrass06/SM_Drygrass06',
 '/Game/Foliage/GroundCover/FlowerPlant01/SM_Flowerplant01',
 '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01',
 '/Game/Foliage/GroundCover/IvyCreeper/SM_Ivy_01',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01Wide',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass02',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass05',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassElatia01Wide',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassMonteCarlo01Wide',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassServicePark',
 '/Game/Props/ServicePark/DeskA/SM_DeskA',
 // Grass color batch 1; Field Grass 01 and Ribwort passed with their fixes in batch 2.
 '/Game/Foliage/GroundCover/DryGrass03/SM_Drygrass03',
 '/Game/Foliage/GroundCover/DryGrass04/SM_Drygrass04',
 '/Game/Foliage/GroundCover/DryGrass05/SM_Drygrass05',
 '/Game/Foliage/GroundCover/DryGrass07/SM_Drygrass07',
 '/Game/Foliage/GroundCover/DryGrass07/SM_Drygrass08',
 '/Game/Foliage/GroundCover/DryGrass09/SM_Drygrass09',
 '/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_01',
 '/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_02',
 '/Game/Foliage/GroundCover/GreenGrassLongExtended01/SM_Greengrass_Extended_long_01',
 '/Game/Foliage/GroundCover/Ribwort/SM_Ribwort_01',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass03',
 // Grass color batch 2.
 '/Game/Foliage/FoliageTypes/StaticMeshes/SM_Grass01',
 '/Game/Foliage/FoliageTypes/StaticMeshes/SM_Grass03',
 '/Game/Foliage/FoliageTypes/StaticMeshes/SM_Grass04',
 '/Game/Foliage/FoliageTypes/StaticMeshes/SM_Grass09',
 '/Game/Foliage/FoliageTypes/StaticMeshes/SM_Grass17',
 '/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper01',
 '/Game/Foliage/GroundCover/DryGrass04/SM_Drygrass04a',
 '/Game/Foliage/GroundCover/Greece/DryStrawGrass/SM_DryStrawGrass_01',
 '/Game/Foliage/GroundCover/Sorrel/SM_Sorrel_01',
 // Nature color batch 3.
 '/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper02',
 '/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper03',
 '/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper04',
 '/Game/Foliage/GroundCover/BroomCreeper/SM_BroomCreeper05',
 '/Game/Foliage/GroundCover/IvyCreeper/SM_Ivy_03',
 '/Game/Foliage/GroundCover/IvyCreeper/SM_Ivy_04',
 '/Game/Foliage/GroundCover/IvyCreeper/SM_Ivy_05',
 '/Game/Foliage/GroundCover/WillowFlower/SM_WillowFlower_01',
 '/Game/Foliage/GroundCover/WillowFlower/SM_WillowFlower_02',
 '/Game/Foliage/GroundCover/WillowFlower/SM_WillowFlower_03',
 '/Game/Foliage/GroundCover/WillowFlower/SM_WillowFlower_04',
 ...HAFREN_TESTED_ASSETS,
]);

export function appearanceTested(path){return tested.has(path)}
export function testingDescription(filter){
 if(filter==='tested')return 'Tested assets are assets that we have evidence of proper rendering.';
 if(filter==='untested')return 'These assets have yet to be tried. Their behavior is unpredictable; there may be bugs or visual glitches.';
 return 'Tested and untested assets will be available for usage.';
}
export function matchesTestingFilter(path,filter){
 return filter==='all'||(filter==='tested'&&appearanceTested(path))||
        (filter==='untested'&&!appearanceTested(path));
}
