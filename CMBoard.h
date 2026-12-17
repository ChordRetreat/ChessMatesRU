/* Rendering and touch geometry for the 640 x 480 CD backdrops.
   Compiled once, from main.m. Coordinates use a1 = 0 throughout. */
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#include <math.h>
#include <ctype.h>
#include "cm_chess.h"

#define R CGRectMake
#define Pt CGPointMake
#define fmt(...) [NSString stringWithFormat:__VA_ARGS__]
static UIColor *ink(unsigned n) {
    return [UIColor colorWithRed:(n>>16)/255.f green:((n>>8)&255)/255.f blue:(n&255)/255.f alpha:1];
}
static NSString *resource(NSString *file) {
    return [[NSBundle mainBundle].resourcePath stringByAppendingPathComponent:
            [@"GameData" stringByAppendingPathComponent:file]];
}
static id dataFile(NSString *name) {
    NSData *data=[NSData dataWithContentsOfFile:resource([name stringByAppendingPathExtension:@"json"])];
    return data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL] : nil;
}
static UIImage *art(NSString *name) {
    static NSCache *cache;
    if (!cache) { cache=[[NSCache alloc] init]; cache.totalCostLimit=7*1024*1024; }
    UIImage *result=[cache objectForKey:name];
    if (!result) {
        result=[UIImage imageWithContentsOfFile:resource([name rangeOfString:@"/"].location!=NSNotFound ? fmt(@"%@.png",name) : fmt(@"Art/%@.png",name))];
        if (result) [cache setObject:result forKey:name cost:result.size.width*result.size.height*4];
    }
    return result;
}
static NSString *sqName(int i) { return fmt(@"%c%d",'a'+i%8,i/8+1); }
static int sqNum(NSString *s, int start) {
    if (s.length<start+2) return -1;
    return [s characterAtIndex:start]-'a'+8*([s characterAtIndex:start+1]-'1');
}
static NSString *pieceID(char p) { return fmt(@"%c%c",isupper(p)?'b':'w',tolower(p)); }
static CGPoint between(CGPoint a, CGPoint b, CGFloat t) {
    return Pt(a.x+(b.x-a.x)*t,a.y+(b.y-a.y)*t);
}
static NSArray *frames(NSString *prefix,int number) {
    NSMutableArray *a=[NSMutableArray array];
    for (int i=0;i<number;i++) {
        UIImage *im=art(fmt(@"%@%d",prefix,i));
        if(im) [a addObject:im];
    }
    return a;
}
@interface CMButton : UIButton
@property(nonatomic,copy) NSString *command;
@property(nonatomic) unsigned paint;
@end
@implementation CMButton
- (void)setHighlighted:(BOOL)pressed {
    [super setHighlighted:pressed]; self.alpha=pressed?0.65:1;
}
@end

@protocol CMInput <NSObject>
- (void)tryMove:(NSString *)uci;
- (void)selectedPiece:(char)p square:(int)s;
@end

@interface CMBoard : UIView {
    CGPoint corners[9][9];
    CGPoint down, finger;
    BOOL dragging;
    int touchStart;
    NSArray *options;
    UIImageView *moving;
}
@property(nonatomic,weak) id<CMInput> listener;
@property(nonatomic) int selected,theme;
@property(nonatomic,copy) NSString *position;
@property(nonatomic,copy) NSArray *legal,*lights,*arrow;
@property(nonatomic) BOOL locked,flipped,flat;
- (void)sync:(const CMGame *)state options:(NSArray *)paths;
- (void)animate:(NSString *)move piece:(char)p capture:(BOOL)capture;
@end

@implementation CMBoard
- (id)initWithFrame:(CGRect)f {
    if ((self=[super initWithFrame:f])) {
        self.clipsToBounds=YES; self.opaque=YES;
        self.contentMode=UIViewContentModeRedraw;
        _selected=-1; touchStart=-1;
        NSArray *rows=dataFile(@"Art/grid");
        for (int y=0;y<9;y++) for (int x=0;x<9;x++) {
            NSArray *point=rows[y][x];
            corners[y][x]=Pt([point[0] floatValue],[point[1] floatValue]);
        }
    }
    return self;
}
- (void)sync:(const CMGame *)state options:(NSArray *)paths {
    _position=[[NSString alloc] initWithBytes:state->board length:64 encoding:NSASCIIStringEncoding];
    if (paths) self.legal=paths;
    else {
        CMMove m[256]; int n=cm_moves(state,m);
        NSMutableArray *a=[NSMutableArray array];
        for (int i=0;i<n;i++) {
            char u[6]; cm_to_uci(m[i],u);
            [a addObject:[NSString stringWithUTF8String:u]];
        }
        self.legal=a;
    }
    self.selected=-1; self.arrow=nil; self.lights=nil;
    [moving removeFromSuperview]; moving=nil;
    dragging=NO; touchStart=-1; [self setNeedsDisplay];
}
- (UIBezierPath *)cell:(int)s {
    if(_flipped)s=63-s;
    int x=s%8,y=7-s/8;
    if(_flat)return [UIBezierPath bezierPathWithRect:R(16+56*x,16+56*y,56,56)];
    UIBezierPath *path=[UIBezierPath bezierPath];
    [path moveToPoint:corners[y][x]];
    [path addLineToPoint:corners[y][x+1]];
    [path addLineToPoint:corners[y+1][x+1]];
    [path addLineToPoint:corners[y+1][x]];
    [path closePath]; return path;
}
- (CGPoint)centerOf:(int)s {
    if(_flipped)s=63-s;
    int x=s%8,y=7-s/8;
    if(_flat)return Pt(44+56*x,44+56*y);
    return between(corners[y][x],corners[y+1][x+1],0.5);
}
- (CGPoint)converted:(UITouch *)t {
    CGPoint p=[t locationInView:self]; return Pt(p.x*(_flat?480:640)/self.bounds.size.width,p.y*480/self.bounds.size.height);
}
- (int)indexAt:(CGPoint)p {
    for(int s=0;s<64;s++) if([[self cell:s] containsPoint:p]) return s;
    return -1;
}
- (BOOL)canSelect:(int)s {
    if (s<0) return NO;
    for (NSString *m in _legal) if (sqNum(m,0)==s) return YES;
    return NO;
}
- (void)touchesBegan:(NSSet *)touches withEvent:(UIEvent *)e {
    if (_locked) return;
    down=finger=[self converted:[touches anyObject]];
    touchStart=[self indexAt:down]; dragging=NO;
    if([self canSelect:touchStart]) {
        _selected=touchStart;
        [self.listener selectedPiece:(char)[_position characterAtIndex:_selected] square:_selected];
    }
    [self setNeedsDisplay];
}
- (void)touchesMoved:(NSSet *)touches withEvent:(UIEvent *)e {
    if (_locked || _selected<0 || touchStart!=_selected) return;
    finger=[self converted:[touches anyObject]];
    if (hypot(finger.x-down.x,finger.y-down.y)>7) dragging=YES;
    [self setNeedsDisplay];
}
- (void)touchesCancelled:(NSSet *)ts withEvent:(UIEvent *)event {
    dragging=NO; touchStart=-1; [self setNeedsDisplay];
}
- (void)touchesEnded:(NSSet *)ts withEvent:(UIEvent *)event {
    if (_locked) return;
    int to=[self indexAt:[self converted:[ts anyObject]]];
    dragging=NO; touchStart=-1;
    if (to<0) _selected=-1;
    else if(_selected>=0 && to!=_selected) {
        NSString *u=[sqName(_selected) stringByAppendingString:sqName(to)];
        _selected=-1; [self.listener tryMove:u];
    }
    [self setNeedsDisplay];
}
- (UIImage *)sprite:(char)p {
    return art(fmt(@"%@piece-%@",_flat?@"Flat/":@"",pieceID(p)));
}
- (CGRect)pieceRect:(char)p at:(int)s {
    CGPoint c=[self centerOf:s];
    if(_flat)return R(c.x-27,c.y-27,54,54);
    UIImage *img=[self sprite:p];
    CGFloat k=0.87-0.029*((_flipped?63-s:s)/8);
    CGSize d=img.size;
    return R(c.x-k*d.width/2,c.y+11-k*d.height,k*d.width,k*d.height);
}
- (void)animate:(NSString *)move piece:(char)p capture:(BOOL)capture {
    int from=sqNum(move,0),to=sqNum(move,2);
    if(from<0 || to<0 || from>63 || to>63 || !isalpha(p))return;
    CGRect a=[self pieceRect:p at:from],b=[self pieceRect:p at:to];
    CGAffineTransform t=CGAffineTransformMakeScale(self.bounds.size.width/(_flat?480:640),self.bounds.size.height/480);
    UIImageView *im=[[UIImageView alloc] initWithImage:[self sprite:p]];
    im.frame=CGRectApplyAffineTransform(a,t); im.tag=to;
    [self addSubview:im]; moving=im; [self setNeedsDisplay];
    if(!_flat && tolower(p)!='p') {
        im.animationImages=frames(fmt(@"turn-%@",pieceID(p)),8);
        im.animationDuration=0.30; im.animationRepeatCount=1;
        im.contentMode=UIViewContentModeScaleAspectFit; [im startAnimating];
    }
    [UIView animateWithDuration:0.31 animations:^{ im.frame=CGRectApplyAffineTransform(b,t); }
      completion:^(BOOL done) {
        [im removeFromSuperview]; if (moving!=im) return;
        moving=nil; [self setNeedsDisplay];
        if (capture) {
            UIImageView *smoke=[[UIImageView alloc] initWithFrame:CGRectInset(im.frame,-6,-5)];
            smoke.contentMode=UIViewContentModeScaleAspectFit;
            smoke.animationImages=frames(@"puff",6); smoke.animationDuration=0.36;
            smoke.animationRepeatCount=1; [self addSubview:smoke]; [smoke startAnimating];
            [smoke performSelector:@selector(removeFromSuperview) withObject:nil afterDelay:0.4];
        }
    }];
}
- (void)resetMotion {
    dragging=NO;touchStart=-1;
    moving=nil;
    for(UIView *v in self.subviews)[v removeFromSuperview];
    [self setNeedsDisplay];
}
- (void)drawFlatBoard:(CGContextRef)ctx {
    static const unsigned palettes[][2]={{0xf6e8cd,0xa47555},{0xe8eed2,0x679080},
        {0xe8f5fb,0x7699b7},{0xffefca,0x93769e},{0xffefdc,0xc68572},
        {0xf6e6c6,0x819459},{0xffedb5,0xa07042}};
    [ink(0x402841) setFill];UIRectFill(R(0,0,480,480));
    [ink(0xdcae61) setStroke];CGContextSetLineWidth(ctx,1.5);
    CGContextStrokeRect(ctx,R(1,1,478,478));CGContextStrokeRect(ctx,R(15,15,450,450));
    // a1 and h8 are dark. Draw whole-number cell edges without hairline gaps.
    CGContextSaveGState(ctx);CGContextSetShouldAntialias(ctx,NO);
    for(int row=0;row<8;row++)for(int col=0;col<8;col++){
        [ink(palettes[_theme%7][(row+col)&1]) setFill];
        UIRectFill(R(16+col*56,16+row*56,56,56));
    }
    CGContextRestoreGState(ctx);
    UIFont *font=[UIFont boldSystemFontOfSize:13];[ink(0xffdf98) setFill];
    for(int i=0;i<8;i++){
        NSString *file=fmt(@"%c",_flipped?'h'-i:'a'+i), *rank=fmt(@"%d",_flipped?i+1:8-i);
        for(int edge=0;edge<2;edge++){
            CGFloat k=edge?464:0;
            [file drawInRect:R(16+56*i,k,56,16) withFont:font lineBreakMode:NSLineBreakByClipping alignment:NSTextAlignmentCenter];
            [rank drawInRect:R(k,36+56*i,16,16) withFont:font lineBreakMode:NSLineBreakByClipping alignment:NSTextAlignmentCenter];
        }
    }
}
- (void)drawRect:(CGRect)r {
    CGContextRef ctx=UIGraphicsGetCurrentContext();
    CGContextScaleCTM(ctx,self.bounds.size.width/(_flat?480:640),self.bounds.size.height/480);
    if(_flat)[self drawFlatBoard:ctx];
    else [art(fmt(@"board%d",_theme)) drawInRect:R(0,0,640,480)];
    for(int s=0;s<64;s++) {
        BOOL possible=NO;
        if (_selected>=0) for(NSString *m in _legal) {
            if(sqNum(m,0)==_selected && sqNum(m,2)==s) { possible=YES; break; }
        }
        if(s==_selected || possible || [_lights containsObject:@(s)]) {
            UIBezierPath *box=[self cell:s];
            UIColor *c=ink(s==_selected?0xffba24:(possible?0x2aceb0:0xffcd38));
            [[c colorWithAlphaComponent:.57] setFill]; [box fill];
            [c setStroke];box.lineWidth=3; [box stroke];
            if (possible) {
                CGPoint center=[self centerOf:s];
                [ink(0x07564e) setFill];
                [[UIBezierPath bezierPathWithOvalInRect:R(center.x-5,center.y-5,10,10)] fill];
            }
        }
    }
    for(int display=63;display>=0 && _position.length==64;display--) {
        int s=_flipped?63-display:display;
        char p=(char)[_position characterAtIndex:s];
        if(p=='.'|| (dragging && s==_selected) || (moving && moving.tag==s))continue;
        [[self sprite:p] drawInRect:[self pieceRect:p at:s]];
    }
    if (_arrow.count==2 && !dragging && _selected<0) {
        int f=[_arrow[0] intValue],t=[_arrow[1] intValue];
        if(f>=0 && f<64 && t>=0 && t<64 && f!=t) {
            CGPoint a=[self centerOf:f],b=[self centerOf:t];
            CGFloat angle=atan2(b.y-a.y,b.x-a.x);
            UIBezierPath *path=[UIBezierPath bezierPath]; [path moveToPoint:a];[path addLineToPoint:b];
            for(int j=-1;j<2;j+=2) {
                [path moveToPoint:b]; [path addLineToPoint:Pt(b.x-14*cos(angle+j*.54),b.y-14*sin(angle+j*.54))];
            }
            path.lineCapStyle=kCGLineCapRound; path.lineWidth=8;
            [ink(0x572a23) setStroke];[path stroke];path.lineWidth=4;
            [ink(0xffc833) setStroke];[path stroke];
        }
    }
    if(dragging && _selected>=0) {
        char p=(char)[_position characterAtIndex:_selected];
        CGRect a=[self pieceRect:p at:_selected];
        a.origin=Pt(finger.x-a.size.width/2,finger.y-a.size.height);
        [[self sprite:p] drawInRect:a];
    }
}
@end
