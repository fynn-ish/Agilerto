import { Flame, Layers, Mountain, Waves, Wind, Zap } from 'lucide-react'

export const guides = [
  { title: 'Earthquake', hazard: 'earthquake', description: 'Stay safe before, during, and after earthquakes.', icon: Zap },
  { title: 'Typhoon', hazard: 'typhoon', description: 'Prepare and respond to typhoons.', icon: Wind },
  { title: 'Flood', hazard: 'flood', description: 'Safety measures during floods.', icon: Waves },
  { title: 'Fire', hazard: 'fire', description: 'What to do in case of fire.', icon: Flame },
  { title: 'Landslide', hazard: 'landslide', description: 'Stay alert and reduce landslide risks.', icon: Mountain },
  { title: 'Volcanic Activity', hazard: 'volcanic', description: 'Safety tips for volcanic events.', icon: Layers },
]

/* ─── guide content (Before / During / After) ─── */
export const guideContent = {
  Earthquake: {
    before: [
      'Secure heavy furniture and appliances to walls',
      'Prepare an emergency go-bag with water, food, and first-aid kit',
      'Identify safe spots in every room (under sturdy tables)',
      'Practice "Duck, Cover, and Hold" drills with your family',
      'Know the location of utility shut-offs (gas, water, electricity)',
    ],
    during: [
      'Duck, Cover, and Hold — get under sturdy furniture',
      'Stay away from windows, mirrors, and heavy objects',
      'If outdoors, move to an open area away from buildings and power lines',
      'If driving, pull over safely and stay inside the vehicle',
      'Do not use elevators',
    ],
    after: [
      'Check yourself and others for injuries; apply first aid',
      'Inspect your home for structural damage before re-entering',
      'Be prepared for aftershocks',
      'Listen to official advisories from PHIVOLCS and local DRRM offices',
      'Report damage to your barangay DRRM committee',
    ],
    source: 'PHIVOLCS / NDRRMC',
  },
  Typhoon: {
    before: [
      'Monitor PAGASA weather bulletins regularly',
      'Secure roof, windows, and loose outdoor items',
      'Store enough food, water, and medicine for at least 3 days',
      'Charge devices and prepare battery-powered radios',
      'Know your evacuation route and nearest evacuation center',
    ],
    during: [
      'Stay indoors and away from windows',
      'Evacuate immediately if ordered by authorities',
      'Avoid wading in floodwaters — may be contaminated or electrified',
      'Keep monitoring official weather updates',
      'Do not cross flooded rivers or bridges',
    ],
    after: [
      'Wait for official "all clear" before going outside',
      'Check for damaged power lines and report them',
      'Boil or treat drinking water if supply is compromised',
      'Document property damage for insurance and relief claims',
      'Coordinate with barangay officials for relief assistance',
    ],
    source: 'PAGASA / NDRRMC',
  },
  Flood: {
    before: [
      'Know if your area is flood-prone — check DRRM hazard maps',
      'Elevate appliances and important documents',
      'Prepare emergency supplies including life vests if available',
      'Clear drainage systems near your property',
      'Have an evacuation plan ready',
    ],
    during: [
      'Move to higher ground immediately if water is rising',
      'Never walk, swim, or drive through floodwater',
      'Disconnect electrical appliances if safe to do so',
      'Stay away from drainage channels and waterways',
      'Follow evacuation orders from local authorities',
    ],
    after: [
      'Avoid floodwater — it may be contaminated',
      'Clean and disinfect everything that got wet',
      'Watch out for leptospirosis symptoms — seek medical help',
      'Check structural integrity of your home before entering',
      'Report blocked drains or damaged infrastructure',
    ],
    source: 'NDRRMC / DOH',
  },
  Fire: {
    before: [
      'Install smoke detectors and check them monthly',
      'Keep fire extinguishers accessible (kitchen, garage)',
      'Plan and practice a home fire escape route',
      'Never overload electrical outlets or use damaged wiring',
      'Store flammable materials safely away from heat sources',
    ],
    during: [
      'Get out immediately — do not stop to collect belongings',
      'Crawl low under smoke',
      'Feel doors before opening — if hot, use an alternate exit',
      'Call the fire department (BFP) once you are safe',
      'If clothes catch fire: Stop, Drop, and Roll',
    ],
    after: [
      'Do not enter a burned building until authorities permit it',
      'Contact BFP for a fire investigation report',
      'Seek assistance from DSWD for relief and temporary shelter',
      'Salvage important documents and photograph damage',
      'Check for hidden hotspots that could reignite',
    ],
    source: 'BFP / NDRRMC',
  },
  Landslide: {
    before: [
      'Know if your area is landslide-prone — check MGB hazard maps',
      'Watch for warning signs: cracks in ground, tilting trees, unusual water seepage',
      'Avoid building on steep slopes or near cliff edges',
      'Plant trees and vegetation to stabilize slopes',
      'Prepare an evacuation plan for your family',
    ],
    during: [
      'Evacuate immediately if you notice signs of a landslide',
      'Move away from the path of debris — go to higher ground laterally',
      'If indoors, take cover under a sturdy table or desk',
      'Listen for unusual sounds (rumbling, cracking)',
      'Alert neighbors and local authorities',
    ],
    after: [
      'Stay away from the slide area — additional slides may occur',
      'Check for injured or trapped persons if safe',
      'Report the landslide to MGB and local DRRM office',
      'Help neighbors who may need assistance',
      'Follow instructions from local authorities for re-entry',
    ],
    source: 'MGB / NDRRMC',
  },
  'Volcanic Activity': {
    before: [
      'Monitor PHIVOLCS bulletins for alert level changes',
      'Know your distance from the volcano and evacuation zones',
      'Prepare N95 masks or damp cloths for ashfall protection',
      'Secure water supply — cover water tanks and containers',
      'Have your go-bag ready and know the evacuation route',
    ],
    during: [
      'Evacuate immediately when ordered by PHIVOLCS/LGU',
      'Wear masks and goggles during ashfall',
      'Close all windows and doors to prevent ash entry',
      'Stay indoors if not evacuating — avoid low-lying areas',
      'Protect vehicle engines — ash can damage them',
    ],
    after: [
      'Wait for PHIVOLCS to lower the alert level before returning',
      'Clear ash from roofs — heavy buildup can cause collapse',
      'Avoid driving in heavy ashfall — reduces visibility',
      'Seek medical help if experiencing breathing difficulties',
      'Check on livestock and crops; follow DA advisories',
    ],
    source: 'PHIVOLCS / NDRRMC',
  },
}

/* ─── preparedness checklist ─── */
export const checklistItems = [
  { id: 'water', label: 'Drinking water (1 gallon per person per day, 3-day supply)' },
  { id: 'food', label: 'Non-perishable food (3-day supply) and can opener' },
  { id: 'firstaid', label: 'First-aid kit with medications' },
  { id: 'flashlight', label: 'Flashlight with extra batteries' },
  { id: 'radio', label: 'Battery-powered or hand-crank radio' },
  { id: 'documents', label: 'Copies of important documents (IDs, insurance, land titles)' },
  { id: 'cash', label: 'Cash in small denominations' },
  { id: 'clothing', label: 'Extra clothing and blankets' },
  { id: 'whistle', label: 'Whistle to signal for help' },
  { id: 'phone', label: 'Fully charged phone with power bank' },
  { id: 'mask', label: 'Face masks and sanitation supplies' },
  { id: 'contacts', label: 'List of emergency contacts and meeting points' },
]
