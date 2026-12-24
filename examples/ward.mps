* Night cover on a small ward: how many people start in each of six shifts so that
* every four-hour block has enough hands. Each person works two blocks in a row.
NAME ward
ROWS
 N cost
 G b0
 G b4
 G b8
 G b12
 G b16
 G b20
COLUMNS
 m 'MARKER' 'INTORG'
 s0 cost 118.5 b0 1
 s0 b4 1
 s4 cost 104 b4 1
 s4 b8 1
 s8 cost 92 b8 1
 s8 b12 1
 s12 cost 92 b12 1
 s12 b16 1
 s16 cost 99.5 b16 1
 s16 b20 1
 s20 cost 112 b20 1
 s20 b0 1
 m 'MARKER' 'INTEND'
RHS
 r b0 3 b4 4
 r b8 9 b12 8
 r b16 7 b20 5
BOUNDS
 UP b s0 12
 UP b s4 12
 UP b s8 12
 UP b s12 12
 UP b s16 12
 UP b s20 12
ENDATA
