// Pilot brief shared by the editor and the host. Only the host admits a build.
// Keep these capabilities aligned with feature_contract.js and helper_model.js.
export const brief={
 allow:'One useful, immediately testable tool or refinement in the requested mode. Creative ideas welcome. Allow short follow-ups to a prior tool.',
 clarify:'Unclear goal or missing information. Ask what the person was doing and what outcome would help.',
 roughness:'Building or modifying road geometry, bumps, dips or driving physics. Reading sample elevations or flagging grade changes is supported.',
 pavement:'Creating paved or mixed driving surfaces. Contour builds gravel. Measuring or marking possible sections is supported.',
 environment:'Building weather, puddles, new assets or new scenery systems. Tools placing the chosen scenery asset or removing recent matches with review are supported.',
 core:'Requires file access, a new import format, external data, persistent edits, native editor changes, cooking or installation.',
 smaller:'Several independent changes or too large for one preview. Ask for one testable action.',
 advanced:'A complex but feasible integrated tool combining several analyses with multiple interactive steps. Reserve for experienced contributors. Simple combinations such as plotting and jumping are ordinary tools.',
 tweaks:'In feature mode only, the entire request is already available in Quick tweaks.',
 feature:'In layout mode only, the request needs a custom personal tool.',
 slopes:'In feature mode only, the bundled Slope Changes tool satisfies a basic request to find the biggest grade changes and jump to them.',
 example:'In feature mode only, the existing Corner Scout example fully satisfies a basic request to find and jump between sharp bends.'
};

export const ideas={
 grades:['Find sudden slope changes','Mark the five largest changes in grade across this road and let me jump to each one.'],
 section:['Measure a section','Let me mark the start and end of a possible surface change at my current positions and show its length.'],
 straights:['Scout camera locations','Find the longest straight sections and let me jump to each midpoint to inspect camera locations.'],
 scenery:['Check for crowded scenery','Find pairs of recent placements less than two metres apart and let me jump to the nearest road sample for each pair.'],
 progress:['Track my progress','Show my distance to the finish and add buttons to jump to each quarter of the road.'],
 paint:['Count nearby placements','Count recent objects within an adjustable radius of the current road sample.'],
 problem:['Describe a problem','I was trying to … but … . It would help if …']
};

export function opportunities({mode,tool},painted){
 if(mode==='driver')return ['Driver view','straights','grades','progress'];
 if(painted&&['paint','stamp','erase','select'].includes(tool))return ['Scenery editing','scenery','paint','progress'];
 return ['Route planning','grades','straights','progress'];
}

// Responses use reviewed text. Never display arbitrary classifier output.
export const guidance={
 clarify:['What were you trying to do?','Describe one place you got stuck and what you wanted to see or do.','problem'],
 roughness:['What should feel different?','The Wizard can inspect the elevation profile. Changing how the road feels under the tyres needs work on the stage builder. A profile cannot confirm individual bumps.','section'],
 pavement:['Pavement is still experimental','Contour builds a gravel driving surface. You can plan a transition on the map without changing the surface.','section'],
 environment:['That needs stage development','Weather and new environments are outside this preview. You can inspect the scenery you’ve already placed.','scenery','paint'],
 core:['This needs a change to Contour','Personal tools can analyze roads and preview scenery edits. They cannot write files, cook a stage or rewrite the editor.','problem'],
 smaller:['Pick one thing to try first','What single action would save you the most time? Edit your idea above.','problem'],
 advanced:['Start with one analysis','Multi-step analysis tools need team approval. Try a single measurement first or ask the team about access.','grades','progress'],
 tweaks:['Already in Quick tweaks','Open Quick tweaks to try layout, navigation or elevation controls locally.'],
 feature:['Try a new feature','This needs a custom preview panel. Choose New feature on a Wizard-enabled build.'],
 slopes:['Try Slope Changes','Open the finished tool to find grade changes on this road. You can refine it afterwards.'],
 example:['Try Corner Scout','Open the finished example to locate bends on this road. You can refine it afterwards.']
};

export const benefits={
 navigation:'Finding places on the road', visibility:'Making controls or information easier to see',
 analysis:'Checking the route', scenery:'Reviewing scenery', workflow:'Reducing repetitive steps'
};
