// The shape model of each kind of utensil she can measure with (measuring doc, "Setting up her
// utensils"). She names the kind; the numbers here only say which shapes that word can mean, so
// wide that a real one is never outside. They are limits on the FORM (depth for its width), never
// a size in centimetres or ml: no size is ever started, filled or narrowed from this table
// (CLAUDE.md section 5, rule 5).
//
// round         the rim is a circle (a spoon's is an oval)
// depth         depth over the full width of the rim, lowest and highest
// base          width of the flat bottom over the width of the rim
// wall          1 is a straight wall, above 1 rounder, below 1 flaring out at the rim
// foot          may stand on a ring
// thickestWallCm  the picture shows the outside, food goes inside: the range reaches down to
//                 the inside of a wall this thick. ASSUMPTION, to check with a ruler in S18
// extraWidthError, extraShapeError  a spoon is small and does not sit level: wider ranges

export const UTENSILS = {
  katori: { round: true, depth: [0.12, 1.1], base: [0, 1], wall: [0.7, 6], foot: true, thickestWallCm: 0.15, extraWidthError: 0, extraShapeError: 0 },
  glass: { round: true, depth: [0.6, 3], base: [0.4, 1], wall: [0.8, 6], foot: false, thickestWallCm: 0.4, extraWidthError: 0, extraShapeError: 0 },
  cup: { round: true, depth: [0.3, 1.7], base: [0, 1], wall: [0.7, 6], foot: true, thickestWallCm: 0.5, extraWidthError: 0, extraShapeError: 0 },
  chammach: { round: false, depth: [0.05, 0.45], base: [0, 0.3], wall: [1.2, 4], foot: false, thickestWallCm: 0.15, extraWidthError: 0.03, extraShapeError: 0.1 },
  karchi: { round: true, depth: [0.1, 0.9], base: [0, 0.6], wall: [1, 5], foot: false, thickestWallCm: 0.15, extraWidthError: 0.02, extraShapeError: 0.05 },
  plate: { round: true, depth: [0.03, 0.3], base: [0.3, 1], wall: [0.7, 6], foot: true, thickestWallCm: 0.3, extraWidthError: 0, extraShapeError: 0.05 },
};
