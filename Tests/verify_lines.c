/* Host-side companion to verify.py. Uses the exact C engine from the app. */
#include "cm_chess.h"
#include <stdio.h>
#include <string.h>

/* Check generated legal moves as well as validated UCI input. */
static int advertised(const CMGame *g, const char *uci) {
    CMMove options[CM_MAX_MOVES];
    char repr[6];
    int i, n=cm_moves(g,options), hits=0;
    for (i=0;i<n;++i) {
        cm_to_uci(options[i],repr);
        if (!strcmp(repr,uci)) ++hits;
    }
    return hits==1;
}

static int verify_initial(void) {
    int col,rank,i;
    CMMove options[CM_MAX_MOVES];
    static const char *knights[]={"b1a3","b1c3","g1f3","g1h3"};
    CMGame g;
    char uci[5]="a2a3";
    cm_start(&g);
    if (cm_moves(&g,options)!=20) return 0;
    for (col=0;col<8;++col) for (rank=3;rank<=4;++rank) {
        uci[0]=uci[2]=(char)('a'+col);
        uci[3]=(char)('0'+rank);
        if (!advertised(&g,uci)) return 0;
    }
    for (i=0;i<4;++i) if (!advertised(&g,knights[i])) return 0;
    return 1;
}

int main(void) {
    char row[1024], canonical[128];
    CMGame g;
    int n=0, moves=0, mates=0;
    if (!verify_initial()) {
        fputs("Unexpected starting moves\n",stderr);
        return 1;
    }
    /* Each input row is an independent replay. */
    while (fgets(row,sizeof row,stdin)) {
        char *key=strtok(row,"\t"), *expected=strtok(NULL,"\t");
        char *fen=strtok(NULL,"\t"), *move;
        if (!key || !expected || !fen || !cm_fen(&g,fen)) {
            fprintf(stderr,"Bad FEN on replay row %d\n",n+1);
            return 1;
        }
        cm_to_fen(&g,canonical);
        if (strcmp(canonical,fen)!=0) {
            fprintf(stderr,"%s: noncanonical FEN %s, expected %s\n",key,fen,canonical);
            return 1;
        }
        while ((move=strtok(NULL," \r\n\t"))!=NULL) {
            if (!advertised(&g,move) || !cm_uci(&g,move)) {
                cm_to_fen(&g,canonical);
                fprintf(stderr,"%s: illegal or absent %s from %s\n",key,move,canonical);
                return 1;
            }
            ++moves;
        }
        if (*expected=='M') {
            if (!cm_check(&g) || cm_status(&g)!=CM_MATE) {
                fprintf(stderr,"%s: expected mate\n",key);
                return 1;
            }
            ++mates;
        }
        ++n;
    }
    if (!n || ferror(stdin)) return 1;
    printf("20 opening moves, %d paths, %d plies, %d mates\n",n,moves,mates);
    return 0;
}
