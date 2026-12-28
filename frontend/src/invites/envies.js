// L'allure de chaque envie : une couleur pleine, l'encre lisible dessus, un pictogramme au trait (64 × 64).
// Les noms et les réponses viennent du serveur (app/donnees/soiree.yaml).
export const ALLURE = {
  moment: { fond: '#f2b632', encre: '#23120c', d: 'M12 12h17l-3 17a7 7 0 0 1-11 0zM20 33v18M12 52h16M52 12H36l2 17a7 7 0 0 0 11 0zM44 33v18M36 52h16' },
  doux: { fond: '#f08a5d', encre: '#23120c', d: 'M6 44h52M16 44a16 16 0 0 1 32 0M32 12v9M10 23l7 6M54 23l-7 6M18 54h28' },
  fort: { fond: '#c62f24', encre: '#ffffff', d: 'M32 8a24 24 0 1 0 0 48a24 24 0 1 0 0-48M18 23l8 8M26 23l-8 8M38 23l8 8M46 23l-8 8M20 44q4-6 8 0t8 0t8 0' },
  sobre: { fond: '#3c7a4a', encre: '#ffffff', d: 'M32 8a24 24 0 1 0 0 48a24 24 0 1 0 0-48M32 16v32M16 32h32M21 21l22 22M43 21L21 43' },
  hotes: { fond: '#d9467a', encre: '#23120c', d: 'M39 19C31 27 9 27 9 43c0 9 8 14 17 13 15-2 27-14 26-29M36 17c3-3 9-3 12 0s4 8 1 12c-3-1-4-3-4-6-3 1-6 0-7-2-2 1-4 1-6-1 1-1 2-2 4-3zM47 16c0-4 2-7 7-8M17 43c0-4 3-6 7-7' },
  loin: { fond: '#1f7f95', encre: '#ffffff', d: 'M6 33l52-22-15 43-11-17zM32 37l26-26' },
  dessert: { fond: '#6b3f8f', encre: '#ffffff', d: 'M19 29l13 28 13-28zM17 29a15 15 0 1 1 30 0zM26 36l13 6' },
  hasard: { fond: '#f7ecd2', encre: '#23120c', d: 'M11 11h42v42H11zM21 21h.1M43 21h.1M32 32h.1M21 43h.1M43 43h.1' },
}

// La caisse enregistreuse : elle précède chaque prix, pour qu'on lise le gage comme un prix
export const CAISSE = 'M8 36h48v18H8zM14 36l4-16h28l4 16M24 20v-10h22v10M30 15h10M24 28h.1M32 28h.1M40 28h.1M27 45h10'
