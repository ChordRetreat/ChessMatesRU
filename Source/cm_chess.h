/* Portable C99 rules and search for the native iOS game. No global mutable state.
   CMGame is a complete snapshot, including repetition history. Copy it for undo.
   The binary representation is private. Use FEN and a UCI move log for storage. */
#ifndef CM_CHESS_H
#define CM_CHESS_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { CM_WHITE = 0, CM_BLACK = 1 };
enum { CM_PLAY = 0, CM_MATE, CM_STALEMATE, CM_MATERIAL, CM_FIFTY, CM_REPETITION };
enum { CM_MAX_MOVES = 256 };

typedef struct {
    char board[64];             /* a1=0, b1=1 ... h8=63. PNBRQK white, pnbrqk black, . empty */
    int turn;                   /* side to move, CM_WHITE or CM_BLACK */
    int castle, ep;             /* castling mask KQkq, en passant square or -1 */
    int halfmove, fullmove;     /* FEN clocks */
    int history_count;
    uint64_t history[100];
} CMGame;

typedef struct {
    int from, to;
    char promo;                 /* 0, 'q', 'r', 'b' or 'n' */
} CMMove;

void cm_start(CMGame *g);
/* Accepts FEN with optional trailing fields. The teaching diagrams may omit
   kings. This is a syntax check, not a proof of position reachability. */
int cm_fen(CMGame *g, const char *fen);
void cm_to_fen(const CMGame *g, char out[128]);
/* Legal moves on the board, including after a claimable draw. */
int cm_moves(const CMGame *g, CMMove out[CM_MAX_MOVES]);
int cm_check(const CMGame *g);
/* For standard games. Use scripted goals for diagrams with missing kings.
   Checks for mate and stalemate first. The game claims 50-move and threefold
   draws automatically. CM_MATERIAL covers standard insufficient-material cases. */
int cm_status(const CMGame *g);
/* Play validated moves. Return 1 on success. A zero result leaves g untouched.
   Promotions require an explicit piece. Castling uses king coordinates. */
int cm_play(CMGame *g, CMMove move);
int cm_uci(CMGame *g, const char *uci);
void cm_to_uci(CMMove move, char out[6]);
/* Levels 1..10. Returns 1 and a legal move, or 0 if the game is over.
   Pass a varying seed to vary play. Suitable for a background queue. */
int cm_ai(const CMGame *g, int level, unsigned seed, CMMove *out);

#ifdef __cplusplus
}
#endif
#endif
