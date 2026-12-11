// Keep a specific warning available for future assets with unresolved issues.
const CHECK_APPEARANCE = new Set();
const FIXED_DARK = new Set([
 '/Game/Foliage/GroundCover/Greece/FieldGrass/SM_FieldGrass_01',
 '/Game/Foliage/GroundCover/Ribwort/SM_Ribwort_01',
 '/Game/Foliage/GroundCover/Greece/GrassClump/SM_GrassClump_01',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01Wide',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassElatia01Wide',
 '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassMonteCarlo01Wide',
]);

export function assetAdvisory(path){
 return CHECK_APPEARANCE.has(path)
  ? 'May look unusually dark in some stages. Check its appearance in ACR.'
  : FIXED_DARK.has(path)
  ? 'Previously appeared dark. For native foliage, Contour uses a material that tested well in ACR.'
  : '';
}
