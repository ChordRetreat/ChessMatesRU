#import <AVFoundation/AVFoundation.h>
#import "CMBoard.h"

#define GOLD 0xffd77d
#define MILK 0xfff0cc
#define NAVY 0x11223e
#define BLUE 0x233d65
#define ROYAL 0x542d79
#define GREEN 0x11655c
#define RED 0x8c3424
#define D [NSUserDefaults standardUserDefaults]
static BOOL inEnglish;
static NSDictionary *ui;
static NSString *T(NSString *s) { return inEnglish ? (ui[s] ?: s) : s; }
static NSString *languageName(void) { return inEnglish ? @"Text  EN" : @"Текст  RU"; }
static const int poses[]={0,10,0,13,0,20,32340,0,32350,30,0,30450,40,0,50,60};

typedef enum { Menu, Lesson, Puzzle, Play, Library, Intro } CMPage;
static NSArray *topics(void) {
    return @[T(@"Основы тактики"),T(@"Вилка"),T(@"Связка"),T(@"Сквозной удар"),
        T(@"Уничтожение защитника"),T(@"Вскрытое нападение"),T(@"Двойной шах"),T(@"Мат")];
}
static NSArray *subjects(void) {
    return @[T(@"Знакомство с доской"),T(@"Король"),T(@"Король берёт"),T(@"Ладья"),T(@"Ладья берёт"),
        T(@"Слон"),T(@"Слон берёт"),T(@"Ферзь"),T(@"Ферзь берёт"),T(@"Конь"),T(@"Конь берёт"),
        T(@"Пешка"),T(@"Пешка берёт"),T(@"Начальная расстановка"),T(@"Шах"),T(@"Мат"),T(@"Пат"),
        T(@"Рокировка"),T(@"Превращение пешки"),T(@"Взятие на проходе")];
}
static NSString *nameOfLesson(int n) { return n<20 ? subjects()[n] : topics()[n-20]; }
static NSString *audioName(void) { return (@[T(@"Звук  RU"),T(@"Звук  EN"),T(@"Без звука")])[[D integerForKey:@"audio"]%3]; }
static NSString *moveString(CMMove m) {
    char u[6]; cm_to_uci(m,u);return [NSString stringWithUTF8String:u];
}
static NSArray *endpoints(NSString *u) { return @[@(sqNum(u,0)),@(sqNum(u,2))]; }
static NSArray *orArray(NSArray *value, NSArray *backup) { return value.count?value:backup; }

@interface Academy : UIViewController <AVAudioPlayerDelegate, CMInput, UIAlertViewDelegate> {
    UIView *stage, *promotionSheet;
    CGFloat W, left;
    NSArray *lessons, *puzzles, *allIDs, *book, *lastIDs, *choices;
    NSDictionary *words, *quiz, *card, *gestures;
    NSArray *poseList;
    int lastPose;
    CFTimeInterval gestureStart, gestureDuration;
    NSMutableArray *playlist, *moves;
    AVAudioPlayer *voice, *effect;
    UIImageView *speaker;
    UIScrollView *transcript;
    UILabel *caption, *state, *heading;
    CMButton *sound, *next, *autoKey, *viewKey;
    CMBoard *board;
    CMPage page;
    CMGame game;
    int generation, slot, lesson, step, task, turn, ply, difficulty, topic, offset;
    BOOL automatic, completed, awaiting, enlarged, freeStudy;
    int goal, human, pickedSide;
    BOOL preview;
    UIImageView *movie;
    int cue, lastFrame;
    CFTimeInterval cueStart, cueDuration;
    BOOL calledWanda;
    NSString *lastMessage, *promotion;
    char promotionChoice;
}
@end

@implementation Academy
- (BOOL)prefersStatusBarHidden { return YES; }
- (UIInterfaceOrientationMask)supportedInterfaceOrientations { return UIInterfaceOrientationMaskLandscape; }
- (BOOL)shouldAutorotate { return YES; }
- (void)viewDidLoad {
    [super viewDidLoad];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(resumeVoice:)
        name:UIApplicationDidBecomeActiveNotification object:nil];
    self.view.backgroundColor=ink(0x040e1f);
    stage=[UIView new]; [self.view addSubview:stage];
    CGSize size=[UIScreen mainScreen].bounds.size;
    W=MAX(640,round(480*MAX(size.width,size.height)/MIN(size.width,size.height)));
    stage.bounds=R(0,0,W,480); stage.clipsToBounds=YES; stage.backgroundColor=ink(0x081933);
    inEnglish=[D boolForKey:@"englishText"];ui=dataFile(@"interface");
    lessons=dataFile(@"lessons"); puzzles=dataFile(@"puzzles"); words=dataFile(inEnglish?@"en":@"ru");
    if(inEnglish && (!ui.count || words.count!=1158 || !words[@"10"])) {
        inEnglish=NO;words=dataFile(@"ru");[D setBool:NO forKey:@"englishText"];
    }
    gestures=dataFile(@"Gestures/wizard");
    allIDs=[words.allKeys sortedArrayUsingComparator:^NSComparisonResult(NSString *a,NSString *b){
        return [a compare:b options:NSNumericSearch];
    }];
    slot=(int)[D integerForKey:@"player"]; automatic=![D boolForKey:@"manual"];
    if (puzzles.count!=71 || lessons.count!=28 || !words[@"10"] || !art(@"board0") || !art(@"Flat/piece-bk")) {
        [self text:T(@"Данные игры не найдены. Проверьте папку GameData в сборке.") at:R(50,130,W-100,200) size:26 color:MILK]; return;
    }
    pickedSide=[D integerForKey:[self key:@"preferredColor"]]==1;
    NSString *demo=[D stringForKey:@"CMPreview"];
    if([demo isEqual:@"Black"] || [demo isEqual:@"White"]) {
        preview=YES;pickedSide=[demo isEqual:@"Black"];[self playLevel:2 resume:NO];
    } else if([demo isEqual:@"Choice"]) [self levels];
    else if([demo isEqual:@"Intro"] || ![D boolForKey:@"seenIntro2"]) {
        [D setBool:YES forKey:@"seenIntro2"];[self intro];
    } else [self home];
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    CGSize s=self.view.bounds.size;
    CGFloat k=MIN(s.width/W,s.height/480);
    stage.transform=CGAffineTransformMakeScale(k,k);
    stage.center=Pt(s.width/2,s.height/2);
}
- (NSString *)key:(NSString *)k { return fmt(@"p%d.%@",slot,k); }
- (NSString *)playerName { return [D stringForKey:[self key:@"name"]] ?: fmt(T(@"Игрок %d"),slot+1); }
- (BOOL)done:(NSString *)kind index:(int)i { return [D boolForKey:[self key:fmt(@"%@%d",kind,i)]]; }
- (int)total:(NSString *)kind count:(int)count {
    int result=0; for(int i=0;i<count;i++) if([self done:kind index:i])result++;
    return result;
}
- (void)mark:(NSString *)kind index:(int)i {
    [D setBool:YES forKey:[self key:fmt(@"%@%d",kind,i)]];
}
- (void)cancelPending {
    generation++; [NSObject cancelPreviousPerformRequestsWithTarget:self];
    voice.delegate=nil;[voice stop]; voice=nil; [self stopGesture];
    [effect stop]; effect=nil;
}
- (void)clear:(CMPage)mode {
    [self cancelPending];
    for(UIView *v in stage.subviews) [v removeFromSuperview];
    promotionSheet=nil; promotion=nil;
    board=nil; viewKey=nil; speaker=nil; movie=nil;caption=nil; transcript=nil; state=nil; next=nil; sound=nil; autoKey=nil;
    lastIDs=nil; lastMessage=nil; playlist=nil; heading=nil;
    completed=NO; awaiting=NO; enlarged=NO; page=mode;
    UIImageView *sky=[[UIImageView alloc] initWithImage:art(@"board0")];
    sky.frame=R(0,0,W,W*.75);[stage addSubview:sky];
    if(mode!=Menu) sky.alpha=.25;
}
- (UIView *)plate:(CGRect)frame tone:(unsigned)color {
    UIView *view=[[UIView alloc] initWithFrame:frame];
    view.backgroundColor=[ink(color) colorWithAlphaComponent:.97];
    view.layer.cornerRadius=15; view.layer.borderWidth=1.5;
    view.layer.borderColor=ink(0xbd8b52).CGColor;
    [stage addSubview:view]; return view;
}
- (UILabel *)text:(NSString *)value at:(CGRect)frame size:(int)size color:(unsigned)color {
    UILabel *l=[[UILabel alloc] initWithFrame:frame];l.backgroundColor=[UIColor clearColor];
    l.textAlignment=NSTextAlignmentCenter;l.textColor=ink(color);l.text=value;
    l.font=[UIFont boldSystemFontOfSize:size];l.adjustsFontSizeToFitWidth=YES;
    l.minimumScaleFactor=.56;
    [stage addSubview:l];return l;
}
- (UIImageView *)picture:(NSString *)key at:(CGRect)frame {
    UIImageView *im=[[UIImageView alloc] initWithImage:art(key)];
    im.contentMode=UIViewContentModeScaleAspectFit;im.frame=frame; [stage addSubview:im];return im;
}
- (CMButton *)button:(NSString *)title action:(NSString *)cmd at:(CGRect)f tone:(unsigned)c {
    CMButton *b=[[CMButton alloc] initWithFrame:f];b.command=cmd;
    b.backgroundColor=ink(c);b.layer.cornerRadius=10;b.layer.borderWidth=1.2;
    b.layer.borderColor=ink(c==GREEN?0x77d6b7:0xd9a66c).CGColor;
    [b setTitleColor:ink(c==ROYAL?GOLD:MILK) forState:UIControlStateNormal];
    b.titleLabel.font=[UIFont boldSystemFontOfSize:f.size.height>55?23:19];
    b.titleLabel.adjustsFontSizeToFitWidth=YES; b.titleLabel.minimumScaleFactor=.55;
    b.contentEdgeInsets=UIEdgeInsetsMake(1,7,1,7);
    [b setTitle:title forState:UIControlStateNormal];
    [b addTarget:self action:@selector(tapped:) forControlEvents:UIControlEventTouchUpInside];
    [stage addSubview:b];return b;
}
- (void)header:(NSString *)title back:(NSString *)back {
    [self button:([back isEqual:@"home"]?T(@"Меню"):T(@"Назад")) action:back at:R(10,8,90,46) tone:BLUE];
    heading=[self text:title at:R(109,7,W-226,48) size:25 color:GOLD];
    sound=[self button:audioName() action:@"audio" at:R(W-108,8,98,46) tone:BLUE];
}
- (void)voiceBox:(CGRect)frame {
    transcript=[[UIScrollView alloc] initWithFrame:frame];
    transcript.indicatorStyle=UIScrollViewIndicatorStyleWhite;
    [stage addSubview:transcript];
    caption=[[UILabel alloc] init]; caption.numberOfLines=0; caption.textColor=ink(MILK);
    caption.backgroundColor=[UIColor clearColor]; caption.textAlignment=NSTextAlignmentLeft;
    [transcript addSubview:caption];
}
- (void)printLine:(NSString *)s {
    if(!caption)return;
    CGFloat width=transcript.bounds.size.width-6,h=transcript.bounds.size.height;
    caption.text=s;int sz=21; CGSize need;
    do {
        caption.font=[UIFont systemFontOfSize:sz--];
        need=[caption sizeThatFits:CGSizeMake(width,CGFLOAT_MAX)];
    }while (sz>=17 && need.height>h);
    caption.frame=R(3,MAX(0,floor((h-need.height)/2)),width,ceil(need.height));
    transcript.contentSize=CGSizeMake(width,ceil(need.height));
    transcript.contentOffset=CGPointZero;
}
- (void)stopGesture {
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(gestureTick) object:nil];
    poseList=nil;
    [speaker stopAnimating];speaker.animationImages=nil;
    if(page!=Intro && speaker)speaker.image=art(@"wizard");
}
- (void)gestureTick {
    if(!poseList.count || !speaker)return;
    double elapsed=voice?voice.currentTime:CACurrentMediaTime()-gestureStart;
    int n=(int)poseList.count;
    int frame=MAX(0,MIN(n-1,(int)(n*elapsed/gestureDuration)));
    if(frame!=lastPose){
        lastPose=frame;speaker.image=art(fmt(@"Gestures/w%@",poseList[frame]));
    }
    if(frame<n-1)[self performSelector:@selector(gestureTick) withObject:nil afterDelay:.060];
}
- (void)playNext {
    [self stopGesture];
    if(!playlist.count) {
        if(page==Lesson && automatic && !card[@"moves"] && !completed && [card[@"voice"] intValue]!=3650)
            [self performSelector:@selector(advance) withObject:nil afterDelay:.8];
        return;
    }
    NSString *key=[playlist[0] description];[playlist removeObjectAtIndex:0];
    NSString *s=words[key]; int number=[key intValue];
    BOOL reaction=number==23012 || number==23018;
    [self printLine:reaction?(number==23012?T(@"Ванда шепчет…"):T(@"Ванда танцует!")):s ?: lastMessage];
    NSInteger lang=[D integerForKey:@"audio"];
    if(lang!=2) {
        NSString *dir=(lang==1 || !s)?@"en":@"ru";
        NSString *path=resource(fmt(@"%@/%@.wav",dir,key));
        voice=[[AVAudioPlayer alloc] initWithContentsOfURL:[NSURL fileURLWithPath:path] error:NULL];
        voice.delegate=self;
        if(![voice play])voice=nil;
    }
    gestureDuration=voice?MAX(.1,voice.duration):(reaction?(number==23012?1.4:3.5):MAX(1.7,MIN(22,0.07*s.length)));
    if(speaker && reaction) {
        BOOL dance=number==23018;
        speaker.animationImages=frames(dance?@"Reactions/dance":@"Reactions/whisper",dance?35:14);
        speaker.animationDuration=gestureDuration;speaker.animationRepeatCount=1;[speaker startAnimating];
    } else if(speaker && [gestures[key] count]) {
        poseList=gestures[key];gestureStart=CACurrentMediaTime();lastPose=-1;[self gestureTick];
    } else if(s && speaker) {
        speaker.animationImages=frames(@"talk",12);speaker.animationDuration=1.2;
        speaker.animationRepeatCount=0;[speaker startAnimating];
    }
    if(!voice)[self performSelector:@selector(playNext) withObject:nil afterDelay:gestureDuration];
}
- (void)audioPlayerDidFinishPlaying:(AVAudioPlayer *)player successfully:(BOOL)ok {
    if(player==voice) {voice.delegate=nil;voice=nil;[speaker stopAnimating];[self playNext];}
}
- (void)audioPlayerDecodeErrorDidOccur:(AVAudioPlayer *)player error:(NSError *)error {
    [self audioPlayerDidFinishPlaying:player successfully:NO];
}
- (void)resumeVoice:(NSNotification *)note {
    if(voice && !voice.playing)[voice play];
}
- (void)dealloc { [[NSNotificationCenter defaultCenter] removeObserver:self]; }
- (void)say:(NSArray *)ids fallback:(NSString *)s {
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(advance) object:nil];
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(playNext) object:nil];
    [self stopGesture]; voice.delegate=nil;[voice stop];voice=nil;
    lastMessage=s;lastIDs=[ids copy];playlist=[ids mutableCopy];
    if(playlist.count)[self playNext]; else [self printLine:s];
}
- (void)celebrate {
    speaker.animationImages=frames(@"cheer",14); speaker.animationDuration=1.35;
    speaker.animationRepeatCount=1; [speaker startAnimating];
}
// INTRO1.PRX. Each film frame is decoded independently at 10 fps.
// Audio and subtitles follow the current spoken language instead of a fixed
// English-only timer. The separate effects track can play over the voice.
- (AVAudioPlayer *)introAudio:(int)number spoken:(BOOL)spoken {
    NSInteger mode=[D integerForKey:@"audio"];
    if(mode==2 || !number)return nil;
    NSString *f=fmt(@"%@/%d.wav",spoken && mode==0?@"ru":@"en",number);
    AVAudioPlayer *a=[[AVAudioPlayer alloc] initWithContentsOfURL:[NSURL fileURLWithPath:resource(f)] error:NULL];
    a.volume=spoken?1.0:.72;[a play];return a;
}
- (void)intro {
    [self clear:Intro];
    CGFloat ox=(W-640)/2;
    [self picture:@"board0" at:R(ox,0,640,480)];
    speaker=[self picture:@"wizard" at:R(ox+480,0,160,244)];
    movie=[[UIImageView alloc] initWithFrame:R(ox,0,640,480)];[stage addSubview:movie];
    [self plate:R(5,394,W-10,81) tone:NAVY];
    sound=[self button:audioName() action:@"audio" at:R(12,397,101,37) tone:BLUE];
    [self button:languageName() action:@"language" at:R(12,436,101,36) tone:BLUE];
    [self button:T(@"В меню") action:@"home" at:R(W-114,409,100,51) tone:GREEN].tag=886;
    [self voiceBox:R(119,398,W-240,72)];
    cue=0;[self startCue];
}
- (void)startCue {
    [self cancelPending];
    if(cue>=16) { [self home];return; }
    const int spoken[]={0,10,0,13,0,20,32340,0,0,30,0,0,40,0,50,60};
    const int effects[]={22000,0,22001,0,25200,0,0,23017,32350,0,23019,30450,0,22101,0,0};
    const double seconds[]={4.9,8.0,4.1,1.5,.9,3.2,1.3,9.1,1.61,4.5,1.4,1.5,4.1,8.7,1.9,2.4};
    int speech=spoken[cue];
    lastPose=-1; speaker.hidden=!poses[cue];movie.image=nil;
    if(cue==3)movie.image=art(@"Intro/banner");
    if(cue==8 || cue==9)movie.image=art(@"Intro/wand");
    NSString *text=words[fmt(@"%d",speech)];
    if(!text)text=cue==7?T(@"Ванда исполняет свой коронный танец!"):
        cue==13?T(@"Регби кланяется. Держись, Вигби!"):cue==8?T(@"Ванда"):cue==11?T(@"Кхе-кхе…"):@"";
    [self printLine:text];
    effect=[self introAudio:effects[cue] spoken:NO];
    voice=[self introAudio:speech spoken:YES];
    cueDuration=voice?voice.duration+.15:seconds[cue];
    if(!speech)cueDuration=MAX(cueDuration,effect.duration);
    calledWanda=NO;lastFrame=-1;cueStart=CACurrentMediaTime();
    [self movieTick];
}
- (void)movieTick {
    if(page!=Intro)return;
    double t=CACurrentMediaTime()-cueStart;
    if(t>=cueDuration) { cue++;[self startCue];return; }
    int frame=(int)(t*10); NSString *name=nil;
    if(poses[cue]) {
        int n=(int)[gestures[fmt(@"%d",poses[cue])] count];
        int i=MIN(n-1,(int)(n*t/cueDuration));
        if(i>=0 && i!=lastPose) {
            lastPose=i;speaker.image=art(fmt(@"Intro/s%d-%d",poses[cue],i));
        }
    }
    switch(cue) {
        case 0:name=@"fly";frame=MIN(48,frame);break;
        case 2:name=@"dust";frame=MIN(40,frame);break;
        case 4:name=@"puff";frame=MIN(8,frame);break;
        case 7:
            name=@"wanda";frame=MIN(90,frame);
            if(t>=6.5 && !calledWanda) {
                calledWanda=YES;effect.volume=.25;
                voice=[self introAudio:9001 spoken:YES];[self printLine:words[@"9001"]];
            }
            break;
        case 10:name=@"back";frame=MIN(13,frame);break;
        case 12:
            if(t>=.85) {name=@"carpet";frame=MIN(55,(int)(56*(t-.85)/(cueDuration-.85)));}
            break;
        case 13:name=@"rug";frame=MIN(86,frame);break;
        default:break;
    }
    if(name && frame!=lastFrame) {
        lastFrame=frame;
        movie.image=[UIImage imageWithContentsOfFile:resource(fmt(@"Intro/%@%d.png",name,frame))];
    }
    [self performSelector:@selector(movieTick) withObject:nil afterDelay:.046];
}
- (void)home {
    preview=NO; pickedSide=[D integerForKey:[self key:@"preferredColor"]]==1;
    [self clear:Menu];
    CGFloat split=floor(W*.47);
    [self plate:R(14,15,split-14,450) tone:NAVY];
    [self text:@"Chess Mates" at:R(23,26,split-32,54) size:39 color:GOLD].font=[UIFont fontWithName:@"Georgia-Bold" size:39];
    [self text:T(@"Шахматы с Вигби") at:R(27,80,split-40,30) size:21 color:MILK];
    speaker=[self picture:@"wizard" at:R(20,112,split-25,170)];
    [self button:T(@"Вступление") action:@"intro" at:R(26,354,split-40,45) tone:ROYAL];
    sound=[self button:audioName() action:@"audio" at:R(26,405,(split-46)/2,45) tone:BLUE];
    [self button:languageName() action:@"language" at:R(32+(split-46)/2,405,(split-46)/2,45) tone:BLUE];
    [self voiceBox:R(25,285,split-33,65)];
    CGFloat x=split+18,bw=W-x-18;
    [self plate:R(x-5,33,bw+10,416) tone:0x271c40];
    NSArray *titles=@[[self playerName],T(@"Уроки"),T(@"Задачи"),T(@"Играть"),T(@"Мои успехи"),T(@"Реплики Вигби")];
    NSArray *keys=@[@"profiles",@"learn",@"topics",@"levels",@"progress",@"voices"];
    for(int i=0;i<6;i++) {
        CGRect f=R(x+10,48+i*65,bw-20,58);
        [self button:titles[i] action:keys[i] at:f tone:i==3?GREEN:(i==1 || i==2?ROYAL:BLUE)];
        if(i>0 && i<4) [self picture:(@[@"",@"piece-bk",@"gem",@"piece-wn"])[i] at:R(f.origin.x+11,f.origin.y+7,34,43)];
    }
    [self say:@[@240] fallback:T(@"Что выберешь сегодня?")];
}
- (void)profiles {
    [self clear:Menu];[self header:T(@"Кто играет?") back:@"home"];
    [self plate:R(55,75,W-110,360) tone:NAVY];
    for(int i=0;i<3;i++) {
        NSString *n=[D stringForKey:fmt(@"p%d.name",i)] ?: fmt(T(@"Игрок %d"),i+1);
        [self button:n action:fmt(@"player.%d",i) at:R(80,112+83*i,W-343,65) tone:slot==i?GREEN:BLUE];
        [self button:T(@"Изменить имя") action:fmt(@"name.%d",i) at:R(W-252,112+83*i,172,65) tone:ROYAL];
    }
    [self text:T(@"У каждого игрока своя партия и свои достижения.") at:R(75,370,W-150,36) size:18 color:MILK];
}
- (void)lessonsMenu {
    [self clear:Menu];[self header:T(@"Уроки Вигби") back:@"home"];
    [self plate:R(8,63,W-16,404) tone:NAVY];
    CGFloat dx=(W-30)/3;
    for(int i=0;i<21;i++) {
        NSString *title=nameOfLesson(i);
        if([self done:@"l" index:i])title=[@"✓ " stringByAppendingString:title];
        [self button:title action:fmt(@"lesson.%d",i) at:R(19+(i/7)*dx,75+(i%7)*55,dx-8,49)
            tone:[self done:@"l" index:i]?GREEN:(i==20?ROYAL:BLUE)];
    }
}
- (void)topicsMenu {
    [self clear:Menu];[self header:T(@"Шахматная тактика") back:@"home"];
    [self plate:R(10,65,W-20,403) tone:NAVY];
    CGFloat dx=(W-40)/2;
    for(int i=0;i<8;i++) {
        int count=0,passed=0;
        for(int j=0;j<puzzles.count;j++)if([puzzles[j][@"topic"] intValue]==i) {
            count++;if([self done:@"q" index:j])passed++;
        }
        NSString *title=i?fmt(@"%@   %d/%d",topics()[i],passed,count):topics()[0];
        [self button:title action:i?fmt(@"topic.%d",i):@"lesson.20" at:R(24+(i%2)*dx,80+(i/2)*94,dx-8,83)
                 tone:i==0?ROYAL:(passed==count?GREEN:BLUE)];
    }
}
- (void)topicMenu:(int)t {
    topic=t; [self clear:Menu];[self header:topics()[t] back:@"topics"];
    [self plate:R(10,62,W-20,405) tone:NAVY];
    [self button:T(@"Посмотреть разбор") action:fmt(@"lesson.%d",20+t) at:R(28,75,W-56,55) tone:ROYAL];
    int row=0,ex=0,idx=0;CGFloat dx=(W-48)/4;
    for(int i=0;i<puzzles.count;i++) {
        NSDictionary *q=puzzles[i]; if([q[@"topic"] intValue]!=t)continue;
        NSString *label=[q[@"example"] boolValue]?fmt(T(@"Пример %d"),++ex):fmt(T(@"Задача %d"),++idx);
        BOOL passed=[self done:@"q" index:i];
        [self button:passed?fmt(@"✓ %@",label):label action:fmt(@"puzzle.%d",i)
            at:R(28+(row%4)*dx,140+(row/4)*79,dx-8,68) tone:passed?GREEN:BLUE];row++;
    }
}
- (void)levels {
    preview=NO;
    [self clear:Menu];[self header:T(@"Партия с Вигби") back:@"home"];
    [self plate:R(20,72,W-40,377) tone:NAVY];CGFloat dx=(W-84)/5;
    [self text:T(@"Твои фигуры") at:R(41,81,152,52) size:21 color:MILK];
    CGFloat sw=(W-250)/2;
    for(int s=0;s<2;s++) {
        [self button:fmt(@"%@%@",pickedSide==s?@"✓  ":@"",s?T(@"Чёрные"):T(@"Белые")) action:fmt(@"color.%d",s)
           at:R(200+s*(sw+8),82,sw,51) tone:pickedSide==s?GREEN:BLUE].contentEdgeInsets=UIEdgeInsetsMake(1,36,1,4);
        [self picture:s?@"Flat/piece-wk":@"Flat/piece-bk" at:R(205+s*(sw+8),89,36,36)];
    }
    [self text:pickedSide?T(@"Вигби ходит первым. Выбери уровень."):T(@"Ты ходишь первым. Выбери уровень.")
       at:R(42,136,W-84,32) size:18 color:GOLD];
    for(int i=0;i<10;i++)
        [self button:fmt(@"%d%@",i+1,[self done:@"v" index:i]?@"  ✓":@"") action:fmt(@"play.%d",i+1)
               at:R(48+i%5*dx,171+i/5*68,dx-12,61) tone:[self done:@"v" index:i]?GREEN:BLUE];
    [self button:T(@"Вдвоём на одном экране") action:@"play.0" at:R(48,312,W-96,54) tone:ROYAL];
    if([[D arrayForKey:[self key:@"game"]] count])
        [self button:T(@"Продолжить партию") action:@"resume" at:R(48,378,W-96,54) tone:GREEN];
}
- (void)progress {
    [self clear:Menu];[self header:T(@"Мои успехи") back:@"home"];
    [self plate:R(39,81,W-78,356) tone:0x412441];
    int n=[self total:@"l" count:28],p=[self total:@"q" count:71],v=[self total:@"v" count:10];
    [self picture:@"wizard" at:R(54,116,146,238)];
    [self text:[self playerName] at:R(212,109,W-275,58) size:34 color:GOLD];
    NSArray *labels=@[fmt(T(@"Уроки и разборы    %d / 28"),n),fmt(T(@"Примеры и задачи    %d / 71"),p),fmt(T(@"Уровни с победой    %d / 10"),v)];
    BOOL earned[] = {[self total:@"l" count:20]==20,p==71,v>0};
    for(int i=0;i<3;i++) {
        CGRect row=R(207,179+55*i,W-265,45);
        if(earned[i]) [self button:fmt(T(@"%@   ·   Грамота"),labels[i]) action:fmt(@"award.%d",i) at:row tone:GREEN];
        else [self text:labels[i] at:row size:22 color:MILK];
    }
    NSString *status=(p==71 && n==28 && v==10)?T(@"Великий шахматный волшебник"):(p==71?T(@"Мастер тактики"):(n>=20?T(@"Знаток шахмат"):T(@"Ученик Вигби")));
    [self text:status at:R(66,362,W-132,52) size:26 color:GOLD];
}
- (void)certificate:(int)i {
    [self clear:Menu];
    CGFloat dx=(W-640)/2;
    [self picture:(@[@"cert-learn",@"cert-puzzle",@"cert-play"])[i] at:R(dx,0,640,480)];
    if(i<2) {
        UILabel *title=[self text:i==0?T(@"УРОКИ"):T(@"ЗАДАЧИ") at:R(dx+192,53,256,50) size:34 color:0x492410];
        title.backgroundColor=ink(0xffc763);
        UIView *paper=[self plate:R(dx+71,155,498,154) tone:0xffe6bc];
        paper.backgroundColor=ink(0xffe6bc);
        [self text:T(@"Шахматный волшебник Вигби награждает") at:R(dx+80,162,480,35) size:19 color:0x703d1d];
        [self text:[self playerName] at:R(dx+91,201,458,57) size:34 color:0x54254b];
        [self text:i==0?T(@"За освоение шахматных правил"):T(@"За решение всех задач и примеров") at:R(dx+84,260,472,36) size:22 color:0x703d1d];
    } else {
        int best=10; while(best>0 && ![self done:@"v" index:best-1])best--;
        UILabel *title=[self text:fmt(T(@"Победа на уровне %d"),best) at:R(dx+101,36,438,100) size:31 color:GOLD];
        title.backgroundColor=ink(0x392340);title.layer.cornerRadius=16;title.clipsToBounds=YES;
        [self text:[self playerName] at:R(dx+224,340,192,48) size:24 color:0x54254b];
    }
    [self button:T(@"Назад") action:@"progress" at:R(dx+241,399,158,48) tone:ROYAL];
    [self sfx:@"win"];
}
- (void)library:(int)index {
    [self clear:Library];offset=index;[self header:T(@"Реплики Вигби") back:@"home"];
    [self plate:R(14,63,W-28,401) tone:NAVY];
    speaker=[self picture:@"wizard" at:R(32,113,130,220)];
    [self voiceBox:R(181,93,W-219,203)];
    [self button:fmt(T(@"Запись %@     ·     %d из %lu     ·     Найти"),allIDs[index],index+1,(unsigned long)allIDs.count)
      action:@"search" at:R(174,305,W-204,46) tone:ROYAL];
    NSArray *names=@[@"− 25",T(@"Назад"),T(@"Повтор"), T(@"Вперёд"),@"+ 25"];
    CGFloat dx=(W-50)/5;
    for(int i=0;i<5;i++)
        [self button:names[i] action:i==2?@"repeat":fmt(@"clip.%d",index+((int[]){-25,-1,0,1,25})[i])
          at:R(30+i*dx,377,dx-10,63) tone:i==2?GREEN:BLUE];
    [self say:@[allIDs[index]] fallback:@""];
}

- (void)scene:(CMPage)mode title:(NSString *)title back:(NSString *)back {
    [self clear:mode];[self header:title back:back];
    left=MIN(W-202,570); CGFloat panel=W-left;
    [self plate:R(left+1,63,panel-11,407) tone:NAVY];
    board=[[CMBoard alloc] initWithFrame:CGRectZero];
    board.listener=self;board.theme=(int)[D integerForKey:@"board"]%7;
    board.flat=![D boolForKey:@"board3D"];
    [stage insertSubview:board atIndex:1];
    CGFloat x=left+10,c=panel-28;
    state=[self text:@"" at:R(x,68,c,28) size:17 color:GOLD];
    speaker=[self picture:@"wizard" at:R(x,97,c,87)];
    [self voiceBox:R(x,185,c,162)];
    [self button:T(@"Повтор") action:@"repeat" at:R(x,355,c*.48,49) tone:BLUE];
    [self button:T(@"Совет") action:@"hint" at:R(x+c*.52,355,c*.48,49) tone:BLUE];
    next=[self button:T(@"Дальше") action:@"next" at:R(x,411,c,50) tone:GREEN];
    CGFloat dx=(left-14)/5;
    viewKey=[self button:@"" action:@"view" at:R(9,420,dx-4,49) tone:GREEN];
    [self button:T(@"Стиль") action:@"theme" at:R(9+dx,420,dx-4,49) tone:BLUE];
    [self button:T(@"Крупнее") action:@"zoom" at:R(9+dx*2,420,dx-4,49) tone:BLUE];
    [self button:mode==Play?T(@"Отменить ход"):(mode==Puzzle?T(@"Заново"):T(@"Назад"))
         action:@"undo" at:R(9+dx*3,420,dx-4,49) tone:BLUE];
    if(mode==Lesson)
        autoKey=[self button:automatic?T(@"Авто  ✓"):T(@"Вручную") action:@"auto" at:R(9+dx*4,420,dx-4,49) tone:ROYAL];
    else
        [self button:mode==Play?T(@"Сначала"):T(@"Разбор") action:@"again" at:R(9+dx*4,420,dx-4,49) tone:ROYAL];
    [self arrangeBoard];
    UITapGestureRecognizer *tap=[[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(hint)];
    speaker.userInteractionEnabled=YES;[speaker addGestureRecognizer:tap];
}
- (void)arrangeBoard {
    [board resetMotion];
    [viewKey setTitle:board.flat?T(@"Вид 3D"):T(@"Вид 2D") forState:UIControlStateNormal];
    if(board.flat) {
        CGFloat dim=enlarged?480:354;
        board.frame=R(((enlarged?W:left)-dim)/2,enlarged?0:60,dim,dim);
    } else {
        CGFloat width=enlarged?640:left;
        board.frame=R(((enlarged?W:left)-width)/2,240-.375*width,width,.75*width);
    }
    board.contentScaleFactor=MAX(1,MIN(4,[UIScreen mainScreen].scale*MAX([UIScreen mainScreen].bounds.size.width,[UIScreen mainScreen].bounds.size.height)/W));
}
- (void)selectedPiece:(char)p square:(int)s {
    if(page!=Play)return;
    char c=tolower(p);
    NSString *piece=c=='k'?T(@"Король"):c=='q'?T(@"Ферзь"):c=='r'?T(@"Ладья"):c=='b'?T(@"Слон"):c=='n'?T(@"Конь"):T(@"Пешка");
    state.text=fmt(@"%@  ·  %@",piece,sqName(s));
}
- (void)zoom {
    if(board.hidden || (awaiting && !enlarged))return;
    enlarged=!enlarged;
    if(enlarged) {
        UIView *screen=[[UIView alloc] initWithFrame:stage.bounds];
        screen.backgroundColor=ink(NAVY);screen.tag=885;[stage addSubview:screen];
        [stage bringSubviewToFront:board];
        [self button:T(@"Свернуть") action:@"zoom" at:R(W-78,8,74,47) tone:BLUE].tag=884;
    } else {
        [[stage viewWithTag:884] removeFromSuperview];
        [[stage viewWithTag:885] removeFromSuperview];
        [stage insertSubview:board atIndex:1];
    }
    [self arrangeBoard];
}
- (void)showLesson:(int)index {
    lesson=index;step=0;promotionChoice='Q';
    book=lessons[lesson][@"steps"];
    [self scene:Lesson title:nameOfLesson(index) back:index<20?@"learn":(index==20?@"topics":fmt(@"topic.%d",index-20))];
    [self showStep];
}
- (void)showStep {
    [self cancelPending]; completed=NO;awaiting=NO;
    if(enlarged)[self zoom];
    card=book[step];memset(&game,0,sizeof game);memcpy(game.board,[card[@"board"] UTF8String],64);
    int line=[card[@"voice"] intValue];
    if(line==3660)game.board[60]=promotionChoice;
    NSArray *paths=card[@"moves"];
    freeStudy=line==740 || line==1000 || line==1350 || line==2243;
    goal=(line==1030 || line==1050 || line==1080 || line==1100 || line==1580 || line==1590)
        ? [card[@"lights"][0] intValue] : -1;
    game.ep=-1;
    if(freeStudy || goal>=0) [self openPractice];
    else [board sync:&game options:paths?:@[]];
    board.locked=!paths.count;
    board.lights=card[@"lights"]; board.arrow=card[@"arrow"];
    if(goal>=0)board.arrow=nil;
    else if(paths.count==1) {
        board.lights=endpoints(paths.firstObject);
        board.arrow=nil;
    }
    state.text=fmt(@"%d / %lu    ·    %@",step+1,(unsigned long)book.count,paths.count?T(@"Сделай ход"):T(@"Урок Вигби"));
    [next setTitle:line==3650?T(@"Выбрать фигуру"):(paths.count && !freeStudy?T(@"Показать ход"):(step+1==book.count?T(@"Завершить"):T(@"Дальше"))) forState:UIControlStateNormal];
    [[stage viewWithTag:732] removeFromSuperview];
    board.hidden=NO;
    int introSteps[]={5,4,4,3,4,4,3};
    if(lesson>20 && step<introSteps[lesson-21]) {
        NSString *img=(@[@"fork",@"pin",@"skewer",@"remove",@"discovery",@"double",@"mate"])[lesson-21];
        board.hidden=YES;
        UIImageView *im=[self picture:fmt(@"topic-%@",img) at:CGRectInset(board.frame,65,57)];
        im.tag=732;im.userInteractionEnabled=NO;
    }
    int reaction=(line==620 || line==910 || line==970 || line==1490 || line==1830)?23012:(line==680?23018:0);
    [self say:reaction?@[@(reaction),card[@"voice"]]:@[card[@"voice"]] fallback:line==30450?T(@"Кхе-кхе…"):T(@"Вигби делает паузу…")];
}
// A child may choose any path to the illuminated field. Only one
// rook (or queen) is active, and the other pieces remain stationary.
- (void)openPractice {
    game.turn=CM_WHITE;game.ep=-1;
    CMMove list[CM_MAX_MOVES];int count=cm_moves(&game,list);
    NSMutableArray *options=[NSMutableArray array];
    for(int i=0;i<count;i++) {
        CMMove m=list[i];
        if(goal>=0 && game.board[m.from]!=([lessons[lesson][@"id"] intValue]==13?'R':'Q'))continue;
        if(m.promo && m.promo!='q')continue;
        [options addObject:moveString(m)];
    }
    [board sync:&game options:options];
    if(goal>=0)board.lights=@[@(goal)];
}
- (NSString *)recommended {
    if([card[@"voice"] intValue]==30390)return @"d4d5";
    if(freeStudy)return board.legal.firstObject;
    if(goal<0)return [card[@"moves"] firstObject];
    if(!board.legal.count)return nil;
    int start=sqNum(board.legal[0],0);
    int queue[64],first[64],read=0,end=1;
    for(int i=0;i<64;i++)first[i]=-1;
    queue[0]=start;first[start]=start;
    while(read<end) {
        int f=queue[read++];
        CMGame copy=game;copy.board[start]='.';copy.board[f]=game.board[start];
        CMMove list[CM_MAX_MOVES];int count=cm_moves(&copy,list);
        for(int i=0;i<count;i++) {
            int t=list[i].to;
            if(list[i].from!=f || first[t]>=0)continue;
            first[t]=f==start?t:first[f];
            if(t==goal)return [sqName(start) stringByAppendingString:sqName(first[t])];
            queue[end++]=t;
        }
    }
    return nil;
}
- (void)practiceMove:(NSString *)u {
    NSString *actual=nil;
    if(u.length>=4)for(NSString *m in board.legal)if([m hasPrefix:u]) {actual=m;break;}
    if(!actual) { [self hint]; return; }
    int from=sqNum(actual,0),to=sqNum(actual,2);char p=game.board[from];
    if(!cm_uci(&game,actual.UTF8String))return;
    [self openPractice];[board animate:actual piece:p capture:NO];[self sfx:@"move"];
    if(goal==to) {
        // The extracted cards also store the intermediate positions along the
        // original demonstration. Skip them once any route reaches its end.
        while(step+1<book.count) {
            NSDictionary *following=book[step+1];
            if(!following[@"moves"] || ![following[@"lights"] containsObject:@(goal)])break;
            step++;
        }
        board.locked=YES;awaiting=YES;state.text=T(@"Верно!");
        [self performSelector:@selector(finishExercise) withObject:nil afterDelay:.65];
    } else state.text=freeStudy?T(@"Попробуй ещё или нажми «Дальше»"):fmt(T(@"Цель — %@"),sqName(goal));
}
- (void)advance {
    if(page!=Lesson || awaiting || promotionSheet)return;
    if([card[@"voice"] intValue]==3650) { [self choose:@"lesson"];return; }
    if(freeStudy && step+1<book.count && [book[step+1][@"voice"] intValue]==30460)step++;
    if(step+1<book.count){ step++;[self showStep]; return; }
    [self mark:@"l" index:lesson];
    if(lesson<19)[self showLesson:lesson+1];
    else if(lesson==19)[self progress];
    else if(lesson==20)[self topicsMenu];
    else [self topicMenu:lesson-20];
}
- (void)startTask:(int)index {
    task=index;turn=ply=0;quiz=puzzles[index];topic=[quiz[@"topic"] intValue];
    choices=quiz[@"lines"];
    int number=0;
    for(int i=0;i<=index;i++)
        if([puzzles[i][@"topic"] isEqual:quiz[@"topic"]] && [puzzles[i][@"example"] isEqual:quiz[@"example"]])number++;
    NSString *which=[quiz[@"example"] boolValue]?T(@"Пример"):T(@"Задача");
    [self scene:Puzzle title:fmt(@"%@  ·  %@ %d",topics()[topic],which,number)
           back:fmt(@"topic.%d",topic)];
    cm_fen(&game,[quiz[@"fen"] UTF8String]);[board sync:&game options:nil];
    card=quiz[@"steps"][turn];state.text=[quiz[@"example"] boolValue]?T(@"Учебный пример   ·   Ход белых"):T(@"Ход белых");
    [next setTitle:T(@"Показать ход") forState:UIControlStateNormal];
    if([quiz[@"example"] boolValue])board.lights=endpoints(choices[0][0]);
    [self say:quiz[@"intro"] fallback:T(@"Найди ход белых.")];
}
- (void)puzzleReply {
    if(page!=Puzzle)return;
    NSArray *line=choices[0];
    BOOL final=turn>=[quiz[@"turns"] intValue];
    if(ply<line.count && (final || (ply%2)==1)) {
        NSString *u=line[ply++];[self apply:u];
        board.locked=YES;
        [self performSelector:@selector(puzzleReply) withObject:nil afterDelay:.70];
        return;
    }
    awaiting=NO;
    if(final) {
        completed=YES; [self mark:@"q" index:task];board.locked=YES;
        state.text=T(@"Верно!");[self celebrate];
        [next setTitle:quiz[@"complete"]?T(@"К темам"):T(@"Дальше") forState:UIControlStateNormal];
        if(quiz[@"complete"]) {
            [playlist addObjectsFromArray:quiz[@"complete"]];
            if(!voice && [D integerForKey:@"audio"]!=2)[self playNext];
        }
    } else {
        board.locked=NO;card=quiz[@"steps"][turn];
        state.text=T(@"Ещё один ход белых");
        if([quiz[@"example"] boolValue])board.lights=endpoints(line[ply]);
        [board setNeedsDisplay];
    }
}
- (void)showMove:(NSString *)u {
    board.lights=endpoints(u); board.arrow=board.lights; board.selected=-1;
    [board setNeedsDisplay];
}
- (void)hint {
    if(awaiting || completed) return;
    if(page==Play) {
        CMGame copy=game; int g=generation;unsigned seed=arc4random();
        dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),^{
            CMMove best;
            if(!cm_ai(&copy,6,seed,&best))return;
            NSString *u=moveString(best);
            dispatch_async(dispatch_get_main_queue(),^{
                if(generation!=g || page!=Play || awaiting || completed || promotionSheet)return;
                [self showMove:u];char p=tolower(game.board[best.from]);
                int n=p=='k'?28060:p=='q'?28010:p=='b'?28020:p=='n'?28030:p=='r'?28040:28050;
                [self say:@[@(n)] fallback:u];
                state.text=fmt(T(@"Попробуй %@ — %@"),sqName(best.from),sqName(best.to));
            });
        });return;
    }
    if(page==Lesson && ![card[@"moves"] count]) {
        [self say:@[card[@"voice"]] fallback:lastMessage];return;
    }
    NSString *u=page==Lesson?[self recommended]:choices[0][ply];
    if(!u) { [self printLine:T(@"Можешь перейти к следующему шагу.")];return; }
    [self showMove:u];
    [self say:orArray(card[@"help"],@[@3170]) fallback:T(@"Попробуй пойти сюда.")];
    state.text=fmt(@"%@  →  %@",sqName(sqNum(u,0)),sqName(sqNum(u,2)));
}
- (BOOL)apply:(NSString *)u {
    int from=sqNum(u,0),to=sqNum(u,2);char p=game.board[from];
    BOOL capture=game.board[to]!='.' || (tolower(p)=='p' && (from%8)!=(to%8));
    if(!cm_uci(&game,u.UTF8String))return NO;
    if(enlarged && page!=Play)[self zoom];
    generation++;
    [board sync:&game options:nil];board.lights=endpoints(u);
    [board animate:u piece:p capture:capture];
    [self sfx:capture?@"capture":@"move"];
    return YES;
}
- (void)sfx:(NSString *)file {
    if([D integerForKey:@"audio"]==2)return;
    NSString *path=resource(fmt(@"Effects/%@.wav",file));
    if([[NSFileManager defaultManager] fileExistsAtPath:path]) {
        effect=[[AVAudioPlayer alloc] initWithContentsOfURL:[NSURL fileURLWithPath:path] error:NULL];
        effect.volume=.35;[effect play];
    }
}
- (void)tryMove:(NSString *)u {
    if(board.locked || completed || awaiting || promotionSheet)return;
    if(enlarged && page!=Play)[self zoom];
    if(page==Lesson) {
        if(freeStudy || goal>=0) {
            [self practiceMove:u];return;
        }
        if(![card[@"moves"] containsObject:u]) {
            [self hint]; return;
        }
        int f=sqNum(u,0),t=sqNum(u,2);char p=game.board[f];BOOL cap=game.board[t]!='.';
        game.board[f]='.';game.board[t]=p;
        if([u isEqual:@"e1g1"] && p=='K' && game.board[7]=='R') {game.board[7]='.';game.board[5]='R';}
        if(lesson==19 && p=='P' && t%8!=f%8){game.board[t-8]='.';cap=YES;}
        [board sync:&game options:@[]];board.locked=YES;awaiting=YES;
        [board animate:u piece:p capture:cap];[self sfx:cap?@"capture":@"move"];
        [self performSelector:@selector(finishExercise) withObject:nil afterDelay:0.65];
    } else if(page==Puzzle) {
        NSMutableArray *filtered=[NSMutableArray array];
        for(NSArray *line in choices) if(ply<line.count && [line[ply] hasPrefix:u])[filtered addObject:line];
        if(!filtered.count) {
            NSDictionary *feedback=card[@"feedback"];
            NSArray *bad=feedback[u]?:feedback[[u substringToIndex:2]];
            BOOL legal=NO;
            for(NSString *m in board.legal)if([m hasPrefix:u])legal=YES;
            [self say:orArray(legal?(bad?:card[@"wrong"]):card[@"illegal"],legal?@[@3220]:@[@3170])
              fallback:T(@"Попробуй ещё раз.")];
            state.text=legal?T(@"Поищи другой ход"):T(@"Так ходить нельзя");
            return;
        }
        choices=filtered;
        if(![self apply:choices[0][ply]])return;
        ply++;turn++;board.locked=YES;awaiting=YES;
        NSArray *ok=card[@"okByMove"][u]?:card[@"ok"];
        [self say:orArray(ok,@[@30010]) fallback:T(@"Верно!")];
        state.text=T(@"Хороший ход!");
        [self performSelector:@selector(puzzleReply) withObject:nil afterDelay:0.85];
    } else if(page==Play) {
        if(u.length==4)for(NSString *m in board.legal)if(m.length==5 && [m hasPrefix:u]) {
            [self choose:u];return;
        }
        if(![self apply:u]){[self say:@[@3170] fallback:T(@"Так ходить нельзя.")];return;}
        [moves addObject:u];[self afterPlay];
    }
}
- (void)finishExercise {
    if(page!=Lesson)return;
    awaiting=NO;[self advance];
}
- (void)pickPromotion:(CMButton *)sender {
    if(!promotionSheet || ![sender isDescendantOfView:promotionSheet])return;
    NSString *pending=promotion;
    [promotionSheet removeFromSuperview];promotionSheet=nil;promotion=nil;
    if(!sender.tag)return; // Cancel leaves the position and the lesson unchanged.
    char piece=(char)sender.tag;
    if([pending isEqual:@"lesson"]) {
        promotionChoice=(char)toupper(piece);step++;[self showStep];
    } else [self tryMove:fmt(@"%@%c",pending,piece)];
}
- (void)choose:(NSString *)u {
    if(promotionSheet)return;
    promotion=u;
    // Keep the whole chooser on the game's 480-point stage, including in zoom mode.
    promotionSheet=[[UIView alloc] initWithFrame:stage.bounds];
    promotionSheet.backgroundColor=[ink(0x030916) colorWithAlphaComponent:.72];
    promotionSheet.accessibilityViewIsModal=YES;
    [stage addSubview:promotionSheet];
    UIView *panel=[[UIView alloc] initWithFrame:R(floor((W-576)/2),84,576,312)];
    panel.backgroundColor=ink(NAVY);
    panel.layer.cornerRadius=22;panel.layer.borderWidth=2;
    panel.layer.borderColor=ink(0xe4b970).CGColor;
    panel.layer.shadowOpacity=.55;panel.layer.shadowRadius=12;
    panel.layer.shadowOffset=CGSizeMake(0,7);
    [promotionSheet addSubview:panel];
    UILabel *title=[self text:T(@"Выбери фигуру") at:R(98,9,380,50) size:28 color:GOLD];
    [panel addSubview:title];
    for(int i=0;i<2;i++) {
        UIView *line=[[UIView alloc] initWithFrame:R(i?424:41,33,111,2)];
        line.backgroundColor=ink(0xb78a53);[panel addSubview:line];
        UIView *gem=[[UIView alloc] initWithFrame:R(i?407:159,29,10,10)];
        gem.backgroundColor=ink(GOLD);gem.transform=CGAffineTransformMakeRotation(M_PI_4);
        [panel addSubview:gem];
    }
    BOOL white=[u isEqual:@"lesson"] || game.turn==CM_WHITE;
    NSArray *names=@[T(@"Ферзь"),T(@"Ладья"),T(@"Слон"),T(@"Конь")];
    for(int i=0;i<4;i++) {
        char piece="qrbn"[i];
        CMButton *tile=[[CMButton alloc] initWithFrame:R(22+i*136,68,124,150)];
        tile.tag=piece;tile.exclusiveTouch=YES;
        tile.accessibilityLabel=names[i];
        tile.backgroundColor=ink(BLUE);tile.layer.cornerRadius=14;
        tile.layer.borderWidth=1.5;tile.layer.borderColor=ink(0xd9a66c).CGColor;
        CAGradientLayer *glow=[CAGradientLayer layer];
        glow.frame=tile.bounds;glow.cornerRadius=14;
        glow.colors=board.flat ? @[(id)ink(0x42618d).CGColor,(id)ink(0x1b3156).CGColor]
                               : @[(id)ink(0xffedc4).CGColor,(id)ink(0xd5a66c).CGColor];
        [tile.layer insertSublayer:glow atIndex:0];
        // Ask the current board for its own sprite, including the pawn's colour.
        UIImage *image=[board sprite:white?(char)toupper(piece):piece];
        UIImageView *icon=[[UIImageView alloc] initWithImage:image];
        icon.contentMode=UIViewContentModeScaleAspectFit;
        if(board.flat)icon.frame=R(12,9,100,100);
        else {
            CGFloat h=round(1.32*image.size.height);
            icon.frame=R(12,110-h,100,h);
            icon.layer.shadowColor=ink(0x41230c).CGColor;
            icon.layer.shadowOffset=CGSizeMake(0,2);icon.layer.shadowOpacity=.35;icon.layer.shadowRadius=2;
        }
        [tile addSubview:icon];
        UILabel *label=[self text:names[i] at:R(3,111,118,35) size:21 color:board.flat?MILK:NAVY];
        [tile addSubview:label];
        [tile addTarget:self action:@selector(pickPromotion:) forControlEvents:UIControlEventTouchUpInside];
        [panel addSubview:tile];
    }
    CMButton *cancel=[[CMButton alloc] initWithFrame:R(184,232,208,66)];
    cancel.exclusiveTouch=YES;cancel.backgroundColor=ink(BLUE);
    cancel.layer.cornerRadius=12;cancel.layer.borderWidth=1.2;
    cancel.layer.borderColor=ink(0x829cc5).CGColor;
    [cancel setTitle:T(@"Отмена") forState:UIControlStateNormal];
    [cancel setTitleColor:ink(MILK) forState:UIControlStateNormal];
    cancel.titleLabel.font=[UIFont boldSystemFontOfSize:21];
    [cancel addTarget:self action:@selector(pickPromotion:) forControlEvents:UIControlEventTouchUpInside];
    [panel addSubview:cancel];
    panel.alpha=0;panel.transform=CGAffineTransformMakeScale(.93,.93);
    [UIView animateWithDuration:.16 animations:^{panel.alpha=1;panel.transform=CGAffineTransformIdentity;}];
}
- (void)alertView:(UIAlertView *)box clickedButtonAtIndex:(NSInteger)i {
    if(!i)return;
    if(box.tag==405) {
        NSString *n=[[box textFieldAtIndex:0].text stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        if(n.length>0 && n.length<=24)[D setObject:n forKey:[self key:@"name"]];
        [self profiles];
    } else if(box.tag==406) [self playLevel:(int)[D integerForKey:@"newLevel"] resume:NO];
    else if(box.tag==407) {
        NSString *needle=[[box textFieldAtIndex:0].text stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
        if(!needle.length)return;
        NSUInteger hit=[allIDs indexOfObject:needle];
        if(hit==NSNotFound)for(int j=1;j<=allIDs.count;j++){
            NSUInteger candidate=(offset+j)%allIDs.count;
            if([words[allIDs[candidate]] rangeOfString:needle options:NSCaseInsensitiveSearch].location!=NSNotFound){ hit=candidate;break; }
        }
        if(hit!=NSNotFound)[self library:(int)hit];
        else [self say:nil fallback:T(@"Совпадений нет. Нажми «Найти» и напиши другое слово.")];
    }
}
- (void)playLevel:(int)level resume:(BOOL)resume {
    difficulty=level;
    human=resume?([D integerForKey:[self key:@"gameColor"]]==1):pickedSide;
    [self scene:Play title:level?fmt(T(@"Ты за %@   ·   Уровень %d"),human?T(@"чёрных"):T(@"белых"),level):T(@"Игра вдвоём") back:@"home"];
    board.flipped=human==CM_BLACK;
    moves=resume?[[D arrayForKey:[self key:@"game"]] mutableCopy]:[NSMutableArray array];
    [next setTitle:preview?T(@"К выбору цвета"):T(@"Сохранить и выйти") forState:UIControlStateNormal];
    [self restore];
}
- (void)restore {
    [self cancelPending];completed=NO;awaiting=NO;
    cm_start(&game);
    for(NSString *u in moves)if(!cm_uci(&game,u.UTF8String)) {cm_start(&game);moves=[NSMutableArray array];break;}
    [board sync:&game options:nil];
    if(moves.count)board.lights=endpoints(moves.lastObject);
    [self afterPlay];
}
- (void)afterPlay {
    if(!preview) {
        [D setObject:moves forKey:[self key:@"game"]];
        [D setInteger:difficulty forKey:[self key:@"level"]];
        [D setInteger:human forKey:[self key:@"gameColor"]];
    }
    int result=cm_status(&game);
    board.locked=completed=(result!=CM_PLAY);awaiting=NO;
    if(completed) {
        if(enlarged)[self zoom];
        BOOL won=result==CM_MATE && game.turn!=human;
        NSArray *finish=@[@"",T(@"Мат"),T(@"Пат. Ничья"),T(@"Ничья. Мало фигур"),T(@"Ничья. 50 ходов"),T(@"Ничья. Повторение")];
        NSString *s=result==CM_MATE?(game.turn==CM_BLACK?T(@"Мат! Победа белых"):T(@"Мат! Победа чёрных")):finish[result];
        state.text=s;
        if(won && difficulty) {
            BOOL firstWin=![self done:@"v" index:difficulty-1];
            int clip=31090+10*difficulty;
            if(difficulty==1)clip=31260;
            if(difficulty==7 || (!firstWin && (difficulty==3 || difficulty==4)))clip=31250;
            if(!preview)[self mark:@"v" index:difficulty-1];
            [self sfx:@"win"];
            [self say:@[@31320,@(clip)] fallback:s];[self celebrate];
        } else [self say:result==CM_MATE?@[@31270]:nil fallback:s];
        [next setTitle:T(@"К уровням") forState:UIControlStateNormal];return;
    }
    NSString *side=game.turn?T(@"чёрных"):T(@"белых");
    state.text=fmt(T(@"%@Ход %@"),cm_check(&game)?T(@"Шах!   "):@"",side);
    [self say:nil fallback:fmt(T(@"%@. Коснись фигуры, затем поля назначения. Можно и перетащить фигуру."),state.text)];
    if(difficulty && game.turn!=human) {
        awaiting=YES;board.locked=YES;state.text=T(@"Вигби обдумывает ход…");
        [self printLine:fmt(T(@"Вигби играет за %@."),side)];
        [self performSelector:@selector(replyAI) withObject:nil afterDelay:.42];
    }
}
- (void)replyAI {
    CMGame copy=game; int g=generation,level=difficulty;unsigned seed=arc4random();
    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),^{
        CMMove m;BOOL found=cm_ai(&copy,level,seed,&m);
        NSString *u=found?moveString(m):nil;
        dispatch_async(dispatch_get_main_queue(),^{
            if(page!=Play || g!=generation || !awaiting)return;
            if(found && [self apply:u]) { [moves addObject:u];[self afterPlay]; }
            else { awaiting=NO;state.text=T(@"Отмени последний ход."); }
        });
    });
}
- (void)newGame:(int)level {
    if(![[D arrayForKey:[self key:@"game"]] count]) {[self playLevel:level resume:NO];return;}
    [D setInteger:level forKey:@"newLevel"];
    UIAlertView *b=[[UIAlertView alloc] initWithTitle:T(@"Начать новую партию?") message:T(@"Она заменит сохранённую партию этого игрока.")
      delegate:self cancelButtonTitle:T(@"Отмена") otherButtonTitles:T(@"Начать"),nil];
    b.tag=406;[b show];
}

- (void)tapped:(CMButton *)b {
    if(promotionSheet)return;
    NSArray *parts=[b.command componentsSeparatedByString:@"."];
    NSString *op=parts[0];int value=parts.count>1?[parts[1] intValue]:0;
#define IS(x) [op isEqualToString:@x]
    if(IS("home")) [self home];
    else if(IS("profiles")) [self profiles];
    else if(IS("player")) {slot=value;[D setInteger:value forKey:@"player"];[self home];}
    else if(IS("name")) {
        slot=value; [D setInteger:value forKey:@"player"];
        UIAlertView *box=[[UIAlertView alloc] initWithTitle:T(@"Имя игрока") message:T(@"До 24 знаков") delegate:self
                          cancelButtonTitle:T(@"Отмена") otherButtonTitles:T(@"Готово"),nil];
        box.alertViewStyle=UIAlertViewStylePlainTextInput;box.tag=405;
        [box textFieldAtIndex:0].text=[self playerName];[box show];
        [self say:@[@70] fallback:T(@"Введи своё имя.")];
    }
    else if(IS("learn")) [self lessonsMenu];
    else if(IS("lesson")) [self showLesson:value];
    else if(IS("topics")) [self topicsMenu];
    else if(IS("topic")) [self topicMenu:value];
    else if(IS("puzzle")) [self startTask:value];
    else if(IS("levels")) [self levels];
    else if(IS("color")) {pickedSide=value;[D setInteger:value forKey:[self key:@"preferredColor"]];[self levels];}
    else if(IS("play")) [self newGame:value];
    else if(IS("resume")) [self playLevel:(int)[D integerForKey:[self key:@"level"]] resume:YES];
    else if(IS("progress")) [self progress];
    else if(IS("award")) [self certificate:value];
    else if(IS("voices")) [self library:0];
    else if(IS("search")) {
        UIAlertView *box=[[UIAlertView alloc] initWithTitle:T(@"Поиск реплики") message:T(@"Введи номер записи или слово") delegate:self cancelButtonTitle:T(@"Отмена") otherButtonTitles:T(@"Найти"),nil];
        box.alertViewStyle=UIAlertViewStylePlainTextInput;box.tag=407;[box show];
    }
    else if(IS("clip")) [self library:MAX(0,MIN((int)allIDs.count-1,value))];
    else if(IS("intro")) [self intro];
    else if(IS("language")) {
        NSDictionary *other=dataFile(inEnglish?@"ru":@"en");
        if(!ui.count || other.count!=allIDs.count || !other[@"10"])return;
        words=other;inEnglish=!inEnglish;[D setBool:inEnglish forKey:@"englishText"];
        if(page==Intro) {
            [b setTitle:languageName() forState:UIControlStateNormal];
            [sound setTitle:audioName() forState:UIControlStateNormal];
            [(UIButton *)[stage viewWithTag:886] setTitle:T(@"В меню") forState:UIControlStateNormal];
            [self startCue];
        } else [self home];
    }
    else if(IS("view")) {
        board.flat=!board.flat;[D setBool:!board.flat forKey:@"board3D"];
        [self arrangeBoard];
    }
    else if(IS("theme")) {
        board.theme=(board.theme+1)%7;[D setInteger:board.theme forKey:@"board"];[board setNeedsDisplay];
    }
    else if(IS("audio")) {
        [D setInteger:([D integerForKey:@"audio"]+1)%3 forKey:@"audio"];
        [sound setTitle:audioName() forState:UIControlStateNormal];
        if(page==Intro)[self startCue];
        else {[effect stop];[self say:lastIDs fallback:lastMessage];}
    }
    else if(IS("zoom")) [self zoom];
    else if(IS("repeat")) [self say:lastIDs fallback:lastMessage];
    else if(IS("hint")) [self hint];
    else if(IS("auto")) {
        automatic=!automatic;[D setBool:!automatic forKey:@"manual"];
        [autoKey setTitle:automatic?T(@"Авто  ✓"):T(@"Вручную") forState:UIControlStateNormal];
        [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(advance) object:nil];
        if(automatic && !voice && !awaiting)[self say:lastIDs fallback:lastMessage];
    }
    else if(IS("undo")) {
        if(page==Lesson){ step=MAX(0,step-1);[self showStep]; }
        else if(page==Puzzle) [self startTask:task];
        else if(moves.count) {
            if(difficulty && human==CM_BLACK && moves.count==1)return;
            [moves removeLastObject];
            if(difficulty && moves.count && (moves.count%2)!=human)[moves removeLastObject];
            [next setTitle:T(@"Сохранить и выйти") forState:UIControlStateNormal];[self restore];
        }
    }
    else if(IS("again")) {
        if(page==Puzzle) [self showLesson:20+topic];else [self newGame:difficulty];
    }
    else if(IS("next")) {
        if(page==Play) {[self levels];return;}
        if(awaiting)return;
        if(page==Lesson) {
            if(freeStudy) [self advance];
            else if([card[@"moves"] count]) [self tryMove:[self recommended]];
            else [self advance];
        } else if(page==Puzzle) {
            if(completed) {
                if(quiz[@"complete"] || task+1>=puzzles.count)[self topicsMenu];
                else [self startTask:task+1];
            } else [self tryMove:choices[0][ply]];
        }
    }
#undef IS
}
@end

@interface ChessMatesDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation ChessMatesDelegate
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)opts {
    self.window=[[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];
    self.window.rootViewController=[[Academy alloc] init];[self.window makeKeyAndVisible];
    return YES;
}
- (void)applicationDidEnterBackground:(UIApplication *)application { [D synchronize]; }
@end
int main(int argc,char **argv) {
    @autoreleasepool { return UIApplicationMain(argc,argv,nil,NSStringFromClass([ChessMatesDelegate class])); }
}
