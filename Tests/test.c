/* Build from the same directory: cc -std=c99 -O2 cm_chess.c test.c -o test && ./test */
#include "cm_chess.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static int perft(const CMGame *g,int depth)
{
    CMMove m[CM_MAX_MOVES];
    int i,total=0,n=cm_moves(g,m);
    if (depth==1) return n;
    for (i=0;i<n;++i) {
        CMGame tmp=*g;
        int ok=cm_play(&tmp,m[i]);
        assert(ok);
        total+=perft(&tmp,depth-1);
    }
    return total;
}

static void verify(const char *fen,int depth,int expected)
{
    CMGame g;
    char s[128];
    int result;
    assert(cm_fen(&g,fen));
    cm_to_fen(&g,s);
    assert(!strcmp(fen,s));
    result=perft(&g,depth);
    printf("perft(%d) = %d, expected %d\n",depth,result,expected);
    fflush(stdout);
    assert(result==expected);
}

static void run(void)
{
    CMGame g,prev;
    CMMove m;
    int i,l;
    char s[128];
    verify("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",4,197281);
    verify("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",3,97862);
    verify("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",4,43238);
    verify("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",3,9467);
    verify("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",3,62379);
    cm_start(&g);
    prev=g;
    assert(!cm_uci(&g,"e2e5"));
    assert(!cm_uci(&g,"e2e4r"));
    assert(!cm_fen(&g,"8/8/8/8/8/8/8/8 w - a"));
    assert(!cm_fen(&g,"8/8/8/8/8/8/8/8 w - - 0 999999999999"));
    assert(!cm_fen(&g,"8/8/8/8/8/8/8/7"));
    assert(!memcmp(&prev,&g,sizeof(g)));
    assert(cm_uci(&g,"f2f3") && cm_uci(&g,"e7e5") && cm_uci(&g,"g2g4") && cm_uci(&g,"d8h4"));
    assert(cm_status(&g)==CM_MATE && cm_check(&g) && !cm_ai(&g,3,13,&m));
    assert(cm_fen(&g,"k7/2Q5/2K5/8/8/8/8/8 b - - 0 1") && cm_status(&g)==CM_STALEMATE);
    assert(cm_fen(&g,"4k3/8/8/8/8/8/8/4K2B w") && cm_status(&g)==CM_MATERIAL);
    assert(cm_fen(&g,"4k3/8/8/8/8/8/8/4K2R w - - 99 100"));
    assert(cm_uci(&g,"h1g1") && cm_status(&g)==CM_FIFTY);
    assert(cm_fen(&g,"4k3/8/8/8/8/8/8/R3K2R w KQ"));
    assert(cm_uci(&g,"e1c1") && g.board[3]=='R' && !g.castle);
    assert(cm_fen(&g,"4kr2/8/8/8/8/8/8/4K2R w K") && !cm_uci(&g,"e1g1"));
    assert(cm_fen(&g,"4k3/P7/8/8/8/8/8/4K3 w") && cm_uci(&g,"a7a8n") && g.board[56]=='N');
    assert(cm_fen(&g,"4k3/8/8/r4pPK/8/8/8/8 w - f6") && !cm_uci(&g,"g5f6"));
    assert(cm_fen(&g,"4k3/8/8/5pPK/8/8/8/8 w - f6") && cm_uci(&g,"g5f6") && g.board[37]=='.');
    assert(cm_fen(&g,"8/8/5p2/8/4N3/8/8/8 w") && cm_uci(&g,"e4f6"));
    cm_start(&g);
    assert(cm_uci(&g,"e2e4"));
    for (i=0;i<2;++i) {
        assert(cm_status(&g)==CM_PLAY);
        assert(cm_uci(&g,"g8f6") && cm_uci(&g,"g1f3") && cm_uci(&g,"f6g8") && cm_uci(&g,"f3g1"));
    }
    assert(cm_status(&g)==CM_REPETITION);
    for (l=1;l<=10;l++) {
        clock_t start=clock();
        cm_start(&g);
        prev=g;
        assert(cm_ai(&g,l,379,&m));
        assert(!memcmp(&prev,&g,sizeof(g)));
        cm_to_uci(m,s);
        assert(cm_uci(&g,s));
        printf("AI %d: %s (%d ms)\n",l,s,(int)(1000.0*(double)(clock()-start)/CLOCKS_PER_SEC));
        assert(cm_fen(&g,"k7/8/1QK5/8/8/8/8/8 w - - 0 1"));
        assert(cm_ai(&g,l,955,&m) && cm_play(&g,m));
        if (l>=2) assert(cm_status(&g)==CM_MATE);
    }
    puts("PASS");
}

int main(void)
{
    run();
    return 0;
}
