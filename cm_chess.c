/* cm_chess.c - C99 chess rules and a small bounded search. */
#include "cm_chess.h"
#include <stddef.h>
#include <limits.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

enum { WK=1, WQ=2, BK=4, BQ=8 };

static int file_of(int i) { return i & 7; }
static int rank_of(int i) { return i >> 3; }
static int inside(int f,int r) { return (unsigned)f < 8 && (unsigned)r < 8; }
static char lower(char c) { return c >= 'A' && c <= 'Z' ? (char)(c + 'a'-'A') : c; }
static char piece(char c,int side) { return side ? c : (char)(c + 'A'-'a'); }
static int owner(char c) { return c == '.' ? -1 : (c >= 'a' ? CM_BLACK : CM_WHITE); }

static int square(const char *s)
{
    if (s[0]<'a' || s[0]>'h' || s[1]<'1' || s[1]>'8') return -1;
    return s[0]-'a' + 8*(s[1]-'1');
}

static void coords(int i, char *s)
{
    s[0]=(char)('a'+file_of(i));
    s[1]=(char)('1'+rank_of(i));
}

static int blank(char c) { return c==' ' || c=='\t' || c=='\r' || c=='\n'; }

static int next_field(const char **s)
{
    if (**s && !blank(**s)) return 0;
    while (blank(**s)) ++*s;
    return 1;
}

static int number(const char **s, int *out)
{
    int n = 0;
    if (**s<'0' || **s>'9') return 0;
    while (**s>='0' && **s<='9') {
        int d = **s - '0';
        if (n > (INT_MAX-d)/10) return 0;
        n=10*n+d;
        ++*s;
    }
    *out=n;
    return next_field(s);
}

int cm_fen(CMGame *g, const char *s)
{
    CMGame pos;
    int r,f,king[2]={0,0};
    if (!g || !s) return 0;
    memset(&pos,0,sizeof(pos));
    memset(pos.board,'.',64);
    pos.ep=-1;
    pos.fullmove=1;
    while (blank(*s)) ++s;
    for (r=7; r>=0; --r) {
        f=0;
        while (f<8) {
            char c=*s;
            if (!c) return 0;
            ++s;
            if (c>='1' && c<='8') {
                f+=c-'0';
                if (f>8) return 0;
            } else {
                if (!strchr("PNBRQKpnbrqk", c)) return 0;
                if (lower(c)=='k' && ++king[owner(c)]>1) return 0;
                pos.board[r*8+f++]=c;
            }
        }
        if (r && *s++ != '/') return 0;
    }
    if (!next_field(&s)) return 0;
    if (*s) {
        if (*s!='b' && *s!='w') return 0;
        pos.turn=(*s++=='b');
        if (!next_field(&s)) return 0;
    }
    if (*s) {
        if (*s=='-') ++s;
        else while (*s && !blank(*s)) {
            const char *rights="KQkq";
            const char *p=strchr(rights,*s++);
            int flag;
            if (!p) return 0;
            flag=1<<(int)(p-rights);
            if (pos.castle & flag) return 0;
            pos.castle |= flag;
        }
        if (!next_field(&s)) return 0;
    }
    if (*s) {
        if (*s=='-') ++s;
        else {
            int target=square(s);
            if (target<0 || rank_of(target)!=(pos.turn ? 2 : 5)) return 0;
            if (pos.board[target]!='.' ||
                pos.board[target+(pos.turn?8:-8)]!=piece('p',!pos.turn)) return 0;
            pos.ep=target;
            s+=2;
        }
        if (!next_field(&s)) return 0;
    }
    if (*s && !number(&s,&pos.halfmove)) return 0;
    if (*s && (!number(&s,&pos.fullmove) || !pos.fullmove)) return 0;
    if (*s) return 0;
    *g=pos;
    return 1;
}

void cm_start(CMGame *g)
{
    cm_fen(g,"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
}

void cm_to_fen(const CMGame *g,char out[128])
{
    int r,f,i,n=0;
    char *p=out;
    for (r=7;r>=0;--r) {
        for (f=0;f<8;++f) {
            char c=g->board[8*r+f];
            if (c=='.') ++n;
            else {
                if (n) *p++=(char)('0'+n);
                n=0;
                *p++=c;
            }
        }
        if (n) *p++=(char)('0'+n);
        n=0;
        if (r) *p++='/';
    }
    *p++=' ';
    *p++=g->turn?'b':'w';
    *p++=' ';
    if (!g->castle) *p++='-';
    for (i=0;i<4;i++) if (g->castle&(1<<i)) *p++="KQkq"[i];
    *p++=' ';
    if (g->ep<0) *p++='-';
    else { coords(g->ep,p); p+=2; }
    snprintf(p,128-(size_t)(p-out)," %d %d",g->halfmove,g->fullmove);
}

/* Orthogonal, diagonal, then knight displacements. */
static const int df[16]={1,-1,0,0,1,1,-1,-1, 2,2,-2,-2,1,1,-1,-1};
static const int dr[16]={0,0,1,-1,1,-1,1,-1, 1,-1,1,-1,2,-2,2,-2};

static int attacked(const CMGame *g,int sq,int by)
{
    int d,x=file_of(sq),y=rank_of(sq);
    for (d=0;d<8;d++) {
        int f=x+df[d],r=y+dr[d],first=1;
        while (inside(f,r)) {
            char a=g->board[f+8*r];
            if (a!='.') {
                if (owner(a)==by) {
                    char t=lower(a);
                    if (t=='q' || t==(d<4?'r':'b')) return 1;
                    if (first && (t=='k' || (t=='p' && d>=4 && dr[d]==(by?1:-1)))) return 1;
                }
                break;
            }
            f+=df[d]; r+=dr[d]; first=0;
        }
    }
    for (d=8;d<16;d++) {
        int f=x+df[d],r=y+dr[d];
        if (inside(f,r) && g->board[f+8*r]==piece('n',by)) return 1;
    }
    return 0;
}

static int king_square(const CMGame *g,int side)
{
    const char *p=(const char *)memchr(g->board,piece('k',side),64);
    return p?(int)(p-g->board):-1;
}

int cm_check(const CMGame *g)
{
    int k=king_square(g,g->turn);
    return k>=0 && attacked(g,k,!g->turn);
}

static int corner_mask(int sq)
{
    switch (sq) {
        case 0: return WQ;
        case 7: return WK;
        case 56:return BQ;
        case 63:return BK;
        default:return 0;
    }
}

/* Apply a generated move to the board. History is handled separately. */
static void advance(CMGame *g,CMMove m)
{
    int a=m.from,b=m.to,side=g->turn;
    char c=g->board[a],t=lower(c);
    int capture=(g->board[b]!='.');
    g->board[a]='.';
    g->board[b]=m.promo ? piece(m.promo,side) : c;
    if (t=='p' && b==g->ep) g->board[b+(side?8:-8)]='.';
    g->ep=(t=='p' && abs(b-a)==16) ? (a+b)/2 : -1;
    if (t=='k') {
        g->castle &= ~(side ? BK|BQ : WK|WQ);
        if (abs(b-a)==2) {
            int rook=a+(b>a?3:-4);
            g->board[(a+b)/2]=g->board[rook];
            g->board[rook]='.';
        }
    }
    g->castle &= ~(corner_mask(a)|corner_mask(b));
    if (t=='p' || capture) g->halfmove=0;
    else if (g->halfmove<INT_MAX) ++g->halfmove;
    if (side && g->fullmove<INT_MAX) ++g->fullmove;
    g->turn=!side;
}

static int legal(const CMGame *g,int king,CMMove m)
{
    CMGame temp;
    if (king<0) return 1; /* Some of the tutorial diagrams deliberately omit kings. */
    memcpy(&temp,g,offsetof(CMGame,history_count));
    advance(&temp,m);
    return !attacked(&temp,king==m.from?m.to:king,!g->turn);
}

static void emit(const CMGame *g,int king,int a,int b,CMMove *out,int *n)
{
    CMMove m={a,b,0};
    if (!legal(g,king,m)) return;
    if (lower(g->board[a])=='p' && (b<8 || b>=56)) {
        int i;
        for (i=0;i<4 && *n<CM_MAX_MOVES;i++) {
            m.promo="qrbn"[i];
            out[(*n)++]=m;
        }
    } else if (*n<CM_MAX_MOVES) out[(*n)++]=m;
}

int cm_moves(const CMGame *g,CMMove out[CM_MAX_MOVES])
{
    int side=g->turn,k=king_square(g,side),n=0,a;
    for (a=0;a<64;a++) {
        int x,y,d;
        char t;
        if (owner(g->board[a])!=side) continue;
        t=lower(g->board[a]);
        x=file_of(a); y=rank_of(a);
        if (t=='p') {
            int step=side?-8:8,b=a+step;
            if ((unsigned)b>=64) continue;
            if (g->board[b]=='.') {
                emit(g,k,a,b,out,&n);
                if (y==(side?6:1) && g->board[b+step]=='.') emit(g,k,a,b+step,out,&n);
            }
            for (d=-1;d<=1;d+=2) {
                char target;
                if ((unsigned)(x+d)>=8) continue;
                target=g->board[b+d];
                if (b+d==g->ep || (owner(target)==!side && lower(target)!='k'))
                    emit(g,k,a,b+d,out,&n);
            }
        } else {
            int start=t=='n'?8:t=='b'?4:0;
            int end=t=='n'?16:t=='r'?4:8;
            for (d=start;d<end;d++) {
                int f=x+df[d],r=y+dr[d];
                while (inside(f,r)) {
                    int b=f+8*r;
                    char target=g->board[b];
                    if (owner(target)==side || lower(target)=='k') break;
                    emit(g,k,a,b,out,&n);
                    if (target!='.' || t=='n' || t=='k') break;
                    f+=df[d]; r+=dr[d];
                }
            }
            if (t=='k' && a==(side?60:4) && g->castle && !attacked(g,a,!side)) {
                if ((g->castle&(side?BK:WK)) && g->board[a+3]==piece('r',side) &&
                    g->board[a+1]=='.' && g->board[a+2]=='.' && !attacked(g,a+1,!side))
                    emit(g,k,a,a+2,out,&n);
                if ((g->castle&(side?BQ:WQ)) && g->board[a-4]==piece('r',side) &&
                    g->board[a-1]=='.' && g->board[a-2]=='.' && g->board[a-3]=='.' &&
                    !attacked(g,a-1,!side)) emit(g,k,a,a-2,out,&n);
            }
        }
    }
    return n;
}
 
/* Repetition includes the en passant target only when there is a legal capture. */
static int repetition_ep(const CMGame *g)
{
    if (g->ep>=0) {
        int d,base=g->ep+(g->turn?8:-8);
        for (d=-1;d<=1;d+=2) {
            CMMove m={base+d,g->ep,0};
            if ((unsigned)(file_of(base)+d)<8 && g->board[base+d]==piece('p',g->turn) &&
                legal(g,king_square(g,g->turn),m)) return g->ep;
        }
    }
    return -1;
}

static uint64_t key(const CMGame *g)
{
    uint64_t h=UINT64_C(14695981039346656037);
    int i;
    for (i=0;i<64;i++) h=(h^(unsigned char)g->board[i])*UINT64_C(1099511628211);
    return h^(unsigned)(g->castle+16*g->turn+32*(repetition_ep(g)+1));
}

static int repeated(const CMGame *g)
{
    int i,seen=1;
    uint64_t h;
    if (g->history_count<8) return 0;
    h=key(g);
    for (i=g->history_count-2;i>=0;i-=2)
        if (g->history[i]==h && ++seen>=3) return 1;
    return 0;
}

static void push(CMGame *g,CMMove m)
{
    int castle=g->castle;
    if (g->history_count>=100) {
        memmove(g->history,g->history+1,99*sizeof(g->history[0]));
        g->history_count=99;
    }
    g->history[g->history_count++]=key(g);
    advance(g,m);
    if (!g->halfmove || g->castle!=castle) g->history_count=0;
}

static int insufficient(const CMGame *g)
{
    int i,knights=0,bishops=0,all=0;
    for (i=0;i<64;i++) switch (lower(g->board[i])) {
        case '.': case 'k': break;
        case 'n': ++knights; ++all; break;
        case 'b': bishops|=1<<((rank_of(i)+file_of(i))&1); ++all; break;
        default: return 0;
    }
    return all<=1 || (!knights && bishops!=3);
}

static int draw(const CMGame *g)
{
    if (insufficient(g)) return CM_MATERIAL;
    if (g->halfmove>=100) return CM_FIFTY;
    if (repeated(g)) return CM_REPETITION;
    return CM_PLAY;
}

int cm_status(const CMGame *g)
{
    CMMove m[CM_MAX_MOVES];
    if (!cm_moves(g,m)) return cm_check(g)?CM_MATE:CM_STALEMATE;
    return draw(g);
}

static int same(CMMove a,CMMove b)
{
    return a.from==b.from && a.to==b.to && a.promo==b.promo;
}

int cm_play(CMGame *g,CMMove move)
{
    CMMove m[CM_MAX_MOVES];
    int i,n=cm_moves(g,m);
    move.promo=lower(move.promo);
    for (i=0;i<n;i++) if (same(m[i],move)) {
        push(g,m[i]);
        return 1;
    }
    return 0;
}

int cm_uci(CMGame *g,const char *uci)
{
    CMMove m;
    size_t n;
    if (!uci) return 0;
    n=strlen(uci);
    if (n!=4 && n!=5) return 0;
    m.from=square(uci);
    m.to=square(uci+2);
    m.promo=uci[4];
    return cm_play(g,m);
}

void cm_to_uci(CMMove m,char out[6])
{
    coords(m.from,out);
    coords(m.to,out+2);
    out[4]=m.promo;
    out[5]='\0';
}

/* Search. All state is per invocation. Fixed node caps also bound the work
   if clock() is unavailable or has poor resolution on an older device. */
enum { MATE_SCORE=30000, INF=32000 };

static int value(char c)
{
    switch (lower(c)) {
        case 'p':return 100;
        case 'n':return 320;
        case 'b':return 333;
        case 'r':return 510;
        case 'q':return 920;
        default: return 0;
    }
}

static int evaluate(const CMGame *g)
{
    int i,score=0,bishops[2]={0,0},pawns[2][10]={{0}},force=0;
    int king[2]={-1,-1};
    for (i=0;i<64;i++) {
        char c=g->board[i],t=lower(c);
        int side,f,r,center,s;
        if (c=='.') continue;
        side=owner(c);
        f=file_of(i); r=side?7-rank_of(i):rank_of(i);
        center=14-abs(2*f-7)-abs(2*r-7);
        s=value(c);
        if (t!='p') force+=s;
        switch (t) {
            case 'p':
                s+=r*r*2+center;
                ++pawns[side][1+f];
                break;
            case 'n': s+=4*center-(r==0?12:0); break;
            case 'b': s+=2*center-(r==0?8:0); ++bishops[side]; break;
            case 'r': if (r==6) s+=25; break;
            case 'q': s+=center; break;
            case 'k': king[side]=i; break;
        }
        score+=side?-s:s;
    }
    for (i=0;i<=1;i++) {
        int f,s=bishops[i]>1?32:0;
        for (f=1;f<=8;f++) if (pawns[i][f]) {
            s-=14*(pawns[i][f]-1);
            if (!pawns[i][f-1] && !pawns[i][f+1]) s-=11;
        }
        if (king[i]>=0) {
            int k=king[i],x=file_of(k),r=rank_of(k);
            if (force<=2300) s-=5*(abs(2*x-7)+abs(2*r-7));
            else if (r==(i?7:0) && (x<=2 || x>=6)) s+=42;
            else if (r!=(i?7:0)) s-=35;
        }
        score+=i?-s:s;
    }
    return g->turn?-score:score;
}

typedef struct {
    int nodes,limit,millis,stopped;
    clock_t start;
    unsigned random;
} Search;

static unsigned random_number(Search *s)
{
    unsigned x=s->random;
    x^=x<<13; x^=x>>17; x^=x<<5;
    s->random=x;
    return x;
}

static int stop_search(Search *s)
{
    if (++s->nodes>s->limit) s->stopped=1;
    else if (!(s->nodes&63)) {
        clock_t now=clock();
        if (now>=s->start && 1000.0*((double)now-(double)s->start)>=
                (double)s->millis*CLOCKS_PER_SEC) s->stopped=1;
    }
    return s->stopped;
}

static int priority(const CMGame *g,CMMove m)
{
    int gain=value(g->board[m.to]);
    if (g->ep==m.to && lower(g->board[m.from])=='p') gain=100;
    gain+=value(m.promo);
    return gain?gain*16-value(g->board[m.from]):0;
}

static void order_moves(const CMGame *g,CMMove *m,int n)
{
    int scores[CM_MAX_MOVES],i;
    for (i=0;i<n;i++) {
        int p=priority(g,m[i]),j=i;
        CMMove item=m[i];
        while (j>0 && scores[j-1]<p) {
            scores[j]=scores[j-1];
            m[j]=m[j-1];
            --j;
        }
        m[j]=item;
        scores[j]=p;
    }
}

/* Negamax with a short capture extension. Always examine evasions in
   quiescence if checked, up to the same fixed ply bound. */
static int search(Search *s,const CMGame *g,int depth,int extra,int ply,int alpha,int beta)
{
    CMMove m[CM_MAX_MOVES];
    int i,n,quiet=0;
    if (stop_search(s)) return 0;
    n=cm_moves(g,m);
    if (!n) return cm_check(g)?-MATE_SCORE+ply:0;
    if (draw(g)!=CM_PLAY) return 0;
    if (!depth) {
        int score=evaluate(g);
        if (!extra) return score;
        quiet=!cm_check(g);
        if (quiet) {
            if (score>=beta) return score;
            if (score>alpha) alpha=score;
        }
    }
    order_moves(g,m,n);
    for (i=0;i<n;i++) {
        CMGame next;
        int score;
        if (quiet && !priority(g,m[i])) break;
        next=*g;
        push(&next,m[i]);
        score=-search(s,&next,depth?depth-1:0,depth?extra:extra-1,ply+1,-beta,-alpha);
        if (s->stopped) return 0;
        if (score>=beta) return score;
        if (score>alpha) alpha=score;
    }
    return alpha;
}

int cm_ai(const CMGame *g,int level,unsigned seed,CMMove *out)
{
    /* The lowest levels vary move quality. Higher levels progressively
       consider longer replies and capture sequences within tight budgets. */
    static const int max_depth[10]={1,1,1,1,2,2,3,3,4,4};
    static const int extra[10]={0,0,0,1,1,2,2,3,3,4};
    static const unsigned noise[10]={320,200,90,35,0,0,0,0,0,0};
    static const int nodes[10]={300,350,400,750,1500,2500,6500,12000,24000,50000};
    static const int millis[10]={60,80,100,130,180,250,400,600,850,1100};
    CMMove m[CM_MAX_MOVES],chosen;
    int i,d,n;
    Search s;
    if (!g || !out) return 0;
    n=cm_moves(g,m);
    if (!n || draw(g)!=CM_PLAY) return 0;
    level=level<1?0:level>10?9:level-1;
    s.nodes=0; s.limit=nodes[level]; s.millis=millis[level];
    s.start=clock(); s.stopped=0; s.random=seed?seed:17351u;
    for (i=n-1;i>0;i--) {
        int j=(int)(random_number(&s)%(unsigned)(i+1));
        CMMove temp=m[i]; m[i]=m[j]; m[j]=temp;
    }
    /* The first level intentionally makes unforced mistakes. */
    if (!level && random_number(&s)%4!=0) { *out=m[0]; return 1; }
    order_moves(g,m,n);
    chosen=m[0];
    for (d=1;d<=max_depth[level];d++) {
        int best=-INF,index=0;
        for (i=0;i<n;i++) {
            CMGame next=*g;
            int score;
            push(&next,m[i]);
            score=-search(&s,&next,d-1,extra[level],1,-INF,noise[level]?INF:-best);
            if (s.stopped) break;
            if (noise[level] && abs(score)<MATE_SCORE-100)
                score+=(int)(random_number(&s)%(noise[level]+1u));
            if (score>best) { best=score; index=i; }
        }
        if (s.stopped) break;
        chosen=m[index];
        m[index]=m[0]; m[0]=chosen;
        if (best>=MATE_SCORE-2) break;
    }
    *out=chosen;
    return 1;
}
