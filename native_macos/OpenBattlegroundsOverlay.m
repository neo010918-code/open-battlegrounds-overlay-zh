#import <Cocoa/Cocoa.h>

static NSString *OBString(id value) {
    return (!value || value == [NSNull null]) ? @"—" : [value description];
}

static NSString *OBPercentage(id value) {
    if (!value || value == [NSNull null]) return @"—";
    return [NSString stringWithFormat:@"%.1f%%", [value doubleValue] * 100.0];
}

static NSString *OBNumberRange(NSArray *values) {
    if (![values isKindOfClass:[NSArray class]] || values.count == 0) return @"—";
    NSMutableArray<NSString *> *parts = [NSMutableArray array];
    for (id value in values) [parts addObject:OBString(value)];
    return [parts componentsJoinedByString:@"–"];
}

@interface GameOverlayPanel : NSPanel
@end

@implementation GameOverlayPanel
- (BOOL)canBecomeKey { return YES; }
- (BOOL)canBecomeMain { return NO; }
@end

@interface CombatOddsView : NSView
@property(nonatomic, copy) NSString *title;
@property(nonatomic, copy) NSString *detail;
@property(nonatomic, copy) NSString *stage;
@property(nonatomic, strong) NSNumber *win;
@property(nonatomic, strong) NSNumber *tie;
@property(nonatomic, strong) NSNumber *loss;
@property(nonatomic) BOOL ready;
@property(nonatomic) BOOL baseline;
@end

@implementation CombatOddsView

- (instancetype)initWithFrame:(NSRect)frame {
    self = [super initWithFrame:frame];
    if (!self) return nil;
    self.wantsLayer = YES;
    _title = @"战斗胜率";
    _detail = @"等待读取双方场面";
    _stage = @"本地模拟";
    return self;
}

- (void)drawString:(NSString *)string in:(NSRect)rect font:(NSFont *)font color:(NSColor *)color alignment:(NSTextAlignment)alignment {
    NSMutableParagraphStyle *style = [NSMutableParagraphStyle new];
    style.alignment = alignment;
    style.lineBreakMode = NSLineBreakByTruncatingTail;
    [string drawInRect:rect withAttributes:@{NSFontAttributeName: font, NSForegroundColorAttributeName: color,
                                               NSParagraphStyleAttributeName: style}];
}

- (void)drawRect:(NSRect)dirtyRect {
    [super drawRect:dirtyRect];
    NSRect bounds = NSInsetRect(self.bounds, 1, 1);
    NSColor *surface = [NSColor colorWithCalibratedRed:0.055 green:0.061 blue:0.083 alpha:0.98];
    NSColor *violet = [NSColor colorWithCalibratedRed:0.61 green:0.25 blue:0.88 alpha:0.95];
    NSColor *gold = [NSColor colorWithCalibratedRed:0.88 green:0.66 blue:0.27 alpha:1.0];
    NSColor *muted = [NSColor colorWithCalibratedRed:0.66 green:0.69 blue:0.77 alpha:1.0];
    NSBezierPath *panel = [NSBezierPath bezierPathWithRoundedRect:bounds xRadius:7 yRadius:7];
    [surface setFill]; [panel fill];
    [violet setStroke]; panel.lineWidth = 1.25; [panel stroke];
    [gold setFill]; [[NSBezierPath bezierPathWithRect:NSMakeRect(NSMinX(bounds), NSMaxY(bounds) - 3, NSWidth(bounds), 3)] fill];

    [self drawString:self.title.uppercaseString in:NSMakeRect(12, NSMaxY(bounds) - 27, 190, 15)
                font:[NSFont systemFontOfSize:10 weight:NSFontWeightBold] color:NSColor.whiteColor alignment:NSTextAlignmentLeft];
    NSString *tag = self.baseline ? @"部分机制" : self.ready ? self.stage.uppercaseString : @"等待数据";
    [self drawString:tag in:NSMakeRect(NSMaxX(bounds) - 132, NSMaxY(bounds) - 27, 120, 15)
                font:[NSFont monospacedSystemFontOfSize:9 weight:NSFontWeightBold] color:self.baseline ? gold : violet alignment:NSTextAlignmentRight];
    [[NSColor colorWithCalibratedRed:0.20 green:0.22 blue:0.29 alpha:1] setFill];
    [[NSBezierPath bezierPathWithRect:NSMakeRect(NSMinX(bounds) + 1, NSMaxY(bounds) - 35, NSWidth(bounds) - 2, 1)] fill];

    if (!self.ready) {
        [self drawString:self.detail ?: @"等待本地战斗数据" in:NSMakeRect(14, 17, NSWidth(bounds) - 28, 38)
                    font:[NSFont systemFontOfSize:11 weight:NSFontWeightMedium] color:muted alignment:NSTextAlignmentCenter];
        return;
    }
    NSArray<NSString *> *labels = @[@"胜", @"平", @"负"];
    NSArray<NSNumber *> *values = @[self.win ?: @0, self.tie ?: @0, self.loss ?: @0];
    NSArray<NSColor *> *colors = @[[NSColor colorWithCalibratedRed:0.53 green:0.92 blue:0.48 alpha:1],
                                   [NSColor colorWithCalibratedRed:0.79 green:0.74 blue:0.95 alpha:1],
                                   [NSColor colorWithCalibratedRed:1.0 green:0.52 blue:0.50 alpha:1]];
    CGFloat width = NSWidth(bounds) / 3.0;
    for (NSUInteger index = 0; index < labels.count; index++) {
        CGFloat x = NSMinX(bounds) + width * index;
        if (index) {
            [[NSColor colorWithCalibratedRed:0.20 green:0.22 blue:0.29 alpha:1] setFill];
            [[NSBezierPath bezierPathWithRect:NSMakeRect(x, 11, 1, NSHeight(bounds) - 47)] fill];
        }
        [self drawString:labels[index] in:NSMakeRect(x + 4, 57, width - 8, 14)
                    font:[NSFont systemFontOfSize:10 weight:NSFontWeightBold] color:colors[index] alignment:NSTextAlignmentCenter];
        [self drawString:OBPercentage(values[index]) in:NSMakeRect(x + 4, 22, width - 8, 31)
                    font:[NSFont monospacedSystemFontOfSize:24 weight:NSFontWeightBold] color:NSColor.whiteColor alignment:NSTextAlignmentCenter];
    }
}
@end

@interface OverlayContentView : NSView
@property(nonatomic, strong) NSTextField *titleLabel;
@property(nonatomic, strong) NSTextField *subtitleLabel;
@property(nonatomic, strong) NSTextField *resourcesLabel;
@property(nonatomic, strong) CombatOddsView *oddsView;
@property(nonatomic, strong) NSTextView *textView;
@end

@implementation OverlayContentView

- (instancetype)initWithFrame:(NSRect)frame {
    self = [super initWithFrame:frame];
    if (!self) return nil;
    self.wantsLayer = YES;
    self.layer.backgroundColor = [NSColor colorWithCalibratedRed:0.028 green:0.031 blue:0.047 alpha:0.95].CGColor;
    self.layer.borderColor = [NSColor colorWithCalibratedRed:0.44 green:0.17 blue:0.65 alpha:0.92].CGColor;
    self.layer.borderWidth = 1.0;
    self.layer.cornerRadius = 8.0;

    _titleLabel = [NSTextField labelWithString:@"酒馆战棋助手"];
    _titleLabel.font = [NSFont monospacedSystemFontOfSize:12 weight:NSFontWeightBold];
    _titleLabel.textColor = NSColor.whiteColor;
    _titleLabel.translatesAutoresizingMaskIntoConstraints = NO;
    [self addSubview:_titleLabel];

    _subtitleLabel = [NSTextField labelWithString:@"正在读取本地炉石日志…"];
    _subtitleLabel.font = [NSFont systemFontOfSize:10 weight:NSFontWeightRegular];
    _subtitleLabel.textColor = [NSColor colorWithWhite:0.72 alpha:1];
    _subtitleLabel.lineBreakMode = NSLineBreakByTruncatingTail;
    _subtitleLabel.translatesAutoresizingMaskIntoConstraints = NO;
    [self addSubview:_subtitleLabel];

    _resourcesLabel = [NSTextField labelWithString:@"酒馆 —  ·  金币 —  ·  生命 —  ·  护甲 —"];
    _resourcesLabel.font = [NSFont monospacedSystemFontOfSize:10 weight:NSFontWeightBold];
    _resourcesLabel.textColor = [NSColor colorWithCalibratedRed:0.88 green:0.66 blue:0.27 alpha:1.0];
    _resourcesLabel.translatesAutoresizingMaskIntoConstraints = NO;
    [self addSubview:_resourcesLabel];

    _oddsView = [[CombatOddsView alloc] initWithFrame:NSZeroRect];
    _oddsView.translatesAutoresizingMaskIntoConstraints = NO;
    [self addSubview:_oddsView];

    _textView = [[NSTextView alloc] initWithFrame:NSMakeRect(0, 0, NSWidth(frame) - 20, 1)];
    _textView.verticallyResizable = YES;
    _textView.horizontallyResizable = NO;
    _textView.autoresizingMask = NSViewWidthSizable;
    _textView.maxSize = NSMakeSize(CGFLOAT_MAX, CGFLOAT_MAX);
    _textView.textContainer.containerSize = NSMakeSize(NSWidth(frame) - 20, CGFLOAT_MAX);
    _textView.textContainer.widthTracksTextView = YES;
    _textView.editable = NO;
    _textView.selectable = NO;
    _textView.drawsBackground = NO;
    _textView.textContainerInset = NSMakeSize(5, 5);
    _textView.textContainer.lineFragmentPadding = 0;

    NSScrollView *scroll = [[NSScrollView alloc] initWithFrame:NSZeroRect];
    scroll.documentView = _textView;
    scroll.hasVerticalScroller = YES;
    scroll.drawsBackground = NO;
    scroll.borderType = NSNoBorder;
    scroll.translatesAutoresizingMaskIntoConstraints = NO;
    [self addSubview:scroll];

    [NSLayoutConstraint activateConstraints:@[
        [_titleLabel.topAnchor constraintEqualToAnchor:self.topAnchor constant:10],
        [_titleLabel.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:12],
        [_titleLabel.trailingAnchor constraintLessThanOrEqualToAnchor:self.trailingAnchor constant:-12],
        [_subtitleLabel.topAnchor constraintEqualToAnchor:_titleLabel.bottomAnchor constant:2],
        [_subtitleLabel.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:12],
        [_subtitleLabel.trailingAnchor constraintLessThanOrEqualToAnchor:self.trailingAnchor constant:-12],
        [_resourcesLabel.topAnchor constraintEqualToAnchor:_subtitleLabel.bottomAnchor constant:8],
        [_resourcesLabel.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:12],
        [_resourcesLabel.trailingAnchor constraintLessThanOrEqualToAnchor:self.trailingAnchor constant:-12],
        [_oddsView.topAnchor constraintEqualToAnchor:_resourcesLabel.bottomAnchor constant:8],
        [_oddsView.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:10],
        [_oddsView.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-10],
        [_oddsView.heightAnchor constraintEqualToConstant:108],
        [scroll.topAnchor constraintEqualToAnchor:_oddsView.bottomAnchor constant:6],
        [scroll.leadingAnchor constraintEqualToAnchor:self.leadingAnchor constant:10],
        [scroll.trailingAnchor constraintEqualToAnchor:self.trailingAnchor constant:-10],
        [scroll.bottomAnchor constraintEqualToAnchor:self.bottomAnchor constant:-9]
    ]];
    [self renderWaiting];
    return self;
}

- (void)append:(NSString *)line font:(NSFont *)font color:(NSColor *)color to:(NSMutableAttributedString *)content {
    NSDictionary *attributes = @{NSFontAttributeName: font, NSForegroundColorAttributeName: color};
    [content appendAttributedString:[[NSAttributedString alloc] initWithString:[line stringByAppendingString:@"\n"] attributes:attributes]];
}

- (NSString *)minionLine:(NSDictionary *)minion {
    NSString *name = OBString(minion[@"name"]);
    NSString *attack = OBString(minion[@"attack"]);
    NSString *health = OBString(minion[@"health"]);
    NSArray *keywords = [minion[@"keywords"] isKindOfClass:[NSArray class]] ? minion[@"keywords"] : @[];
    NSString *suffix = keywords.count ? [NSString stringWithFormat:@"  [%@]", [keywords componentsJoinedByString:@", "]] : @"";
    return [NSString stringWithFormat:@"◈  %@\n     %@ 攻击  ·  %@ 生命%@", name, attack, health, suffix];
}

- (void)renderWaiting {
    self.subtitleLabel.stringValue = @"正在启动酒馆战棋助手…";
    self.resourcesLabel.stringValue = @"酒馆 —  ·  金币 —  ·  生命 —  ·  护甲 —";
    self.oddsView.ready = NO;
    self.oddsView.baseline = NO;
    self.oddsView.title = @"战斗胜率";
    self.oddsView.detail = @"等待本地炉石日志提供双方场面";
    self.oddsView.stage = @"本地模拟";
    [self.oddsView setNeedsDisplay:YES];
    NSMutableAttributedString *content = [NSMutableAttributedString new];
    [self append:@"本地对局浮窗" font:[NSFont systemFontOfSize:11 weight:NSFontWeightBold] color:[NSColor colorWithCalibratedRed:0.77 green:0.62 blue:1 alpha:1] to:content];
    [self append:@"从本地 Power.log 读取已公开的对局信息。" font:[NSFont systemFontOfSize:11] color:NSColor.lightGrayColor to:content];
    [self.textView.textStorage setAttributedString:content];
}

- (void)renderFeed:(NSDictionary *)feed {
    NSString *phase = feed[@"phase"];
    NSString *prefix = [feed[@"demo"] boolValue] ? @"演示模式 · " : @"";
    if ([phase isEqualToString:@"recruit"] || [phase isEqualToString:@"combat"]) {
        NSString *name = [phase isEqualToString:@"recruit"] ? @"招募阶段" : @"战斗阶段";
        self.subtitleLabel.stringValue = [NSString stringWithFormat:@"%@第 %@ 回合 · %@", prefix, OBString(feed[@"round"]), name];
    } else {
        self.subtitleLabel.stringValue = [prefix stringByAppendingString:OBString(feed[@"status"])];
    }
    NSMutableAttributedString *content = [NSMutableAttributedString new];
    NSFont *heading = [NSFont systemFontOfSize:13 weight:NSFontWeightBold];
    NSFont *body = [NSFont monospacedSystemFontOfSize:11 weight:NSFontWeightRegular];
    NSFont *detail = [NSFont systemFontOfSize:10 weight:NSFontWeightRegular];
    NSColor *primary = NSColor.whiteColor;
    NSColor *secondary = [NSColor colorWithWhite:0.76 alpha:1];
    NSColor *warning = [NSColor colorWithCalibratedRed:1.0 green:0.80 blue:0.43 alpha:1];

    NSDictionary *odds = [feed[@"odds"] isKindOfClass:[NSDictionary class]] ? feed[@"odds"] : @{};
    self.resourcesLabel.stringValue = [NSString stringWithFormat:@"酒馆 %@ 本  ·  金币 %@  ·  生命 %@  ·  护甲 %@", OBString(feed[@"tier"]), OBString(feed[@"gold"]), OBString(feed[@"health"]), OBString(feed[@"armor"])];
    BOOL ready = [odds[@"state"] isEqualToString:@"ready"];
    self.oddsView.ready = ready;
    self.oddsView.baseline = [odds[@"baseline"] boolValue];
    self.oddsView.title = ready ? @"战斗胜率估算" : OBString(odds[@"title"]);
    self.oddsView.detail = OBString(odds[@"detail"]);
    self.oddsView.stage = ready ? ([odds[@"stage"] isEqualToString:@"quick"] ? @"快速估算" : @"细化结果") : @"本地模拟";
    self.oddsView.win = ready ? odds[@"win"] : nil;
    self.oddsView.tie = ready ? odds[@"tie"] : nil;
    self.oddsView.loss = ready ? odds[@"loss"] : nil;
    [self.oddsView setNeedsDisplay:YES];

    NSDictionary *advisor = [feed[@"advisor"] isKindOfClass:[NSDictionary class]] ? feed[@"advisor"] : @{};
    if (advisor.count) {
        [self append:[NSString stringWithFormat:@"战术建议 · %@", OBString(advisor[@"goal"])]
                 font:heading color:primary to:content];
        NSArray *plans = advisor[@"plans"];
        for (NSUInteger index = 0; index < MIN((NSUInteger)3, plans.count); index++) {
            NSDictionary *proposal = plans[index];
            NSArray *steps = proposal[@"steps"];
            if (!steps.count) continue;
            NSString *title = [NSString stringWithFormat:@"%@ · %@", index == 0 ? @"下一步" : @"备选", steps[0]];
            [self append:title font:[NSFont systemFontOfSize:index == 0 ? 12 : 10 weight:NSFontWeightSemibold]
                     color:index == 0 ? warning : primary to:content];
            if (steps.count > 1) {
                NSArray *continuation = [steps subarrayWithRange:NSMakeRange(1, steps.count - 1)];
                [self append:[@"后续 · " stringByAppendingString:[continuation componentsJoinedByString:@" → "]]
                         font:detail color:secondary to:content];
            }
            if ([proposal[@"reason"] length]) [self append:proposal[@"reason"] font:detail color:secondary to:content];
        }
        NSArray *options = advisor[@"options"];
        if (options.count) {
            [self append:[@"候选 · " stringByAppendingString:[options componentsJoinedByString:@"、"]]
                     font:detail color:secondary to:content];
        }
        NSArray *directions = advisor[@"directions"];
        if (directions.count) {
            [self append:@"" font:detail color:secondary to:content];
            [self append:@"运营方向" font:heading color:primary to:content];
            for (NSDictionary *direction in directions) {
                [self append:OBString(direction[@"title"]) font:detail color:warning to:content];
                for (NSString *key in @[@"cards", @"advice", @"stats"]) {
                    if ([direction[key] length]) [self append:direction[key] font:detail color:secondary to:content];
                }
            }
        }
        if ([advisor[@"meta_status"] length]) [self append:advisor[@"meta_status"] font:detail color:secondary to:content];
        if ([advisor[@"notice"] length]) [self append:advisor[@"notice"] font:detail color:secondary to:content];
        [self append:@"" font:detail color:secondary to:content];
    }

    NSDictionary *position = [feed[@"positioning"] isKindOfClass:[NSDictionary class]] ? feed[@"positioning"] : @{};
    NSArray *order = position[@"order"];
    if (order.count) {
        [self append:@"站位参考 · 从左到右" font:heading color:primary to:content];
        [self append:[order componentsJoinedByString:@" → "] font:detail color:warning to:content];
        [self append:OBString(position[@"reason"]) font:detail color:secondary to:content];
        [self append:@"" font:detail color:secondary to:content];
    }

    if (ready) {
        NSString *fidelity = self.oddsView.baseline ? @"模拟覆盖 · 部分机制" : @"模拟覆盖 · 已支持的场面规则";
        [self append:fidelity font:[NSFont systemFontOfSize:10 weight:NSFontWeightBold] color:self.oddsView.baseline ? warning : [NSColor colorWithCalibratedRed:0.53 green:0.92 blue:0.48 alpha:1] to:content];
        [self append:[odds[@"stage"] isEqualToString:@"quick"] ? @"快速估算，正在增加样本" : @"已完成本地模拟" font:detail color:secondary to:content];
        if ([odds[@"baseline"] boolValue]) {
            [self append:@"以下效果未计入模拟。" font:detail color:warning to:content];
            NSArray *blockers = [odds[@"blockers"] isKindOfClass:[NSArray class]] ? odds[@"blockers"] : @[];
            for (NSUInteger index = 0; index < MIN((NSUInteger)2, blockers.count); index++) [self append:[@"• " stringByAppendingString:OBString(blockers[index])] font:detail color:warning to:content];
            if (blockers.count > 2) [self append:[NSString stringWithFormat:@"• 另有 %lu 项效果", (unsigned long)(blockers.count - 2)] font:detail color:warning to:content];
        }
        NSArray *interval = [odds[@"interval"] isKindOfClass:[NSArray class]] ? odds[@"interval"] : @[];
        if (interval.count == 2) [self append:[NSString stringWithFormat:@"场面可信度 %@ · 95%% 胜率区间 %@–%@", OBString(odds[@"confidence"]), OBPercentage(interval[0]), OBPercentage(interval[1])] font:detail color:secondary to:content];
        if (odds[@"first_attacker"]) [self append:OBString(odds[@"first_attacker"]) font:detail color:secondary to:content];
        if (odds[@"dealt"] && odds[@"dealt"] != [NSNull null]) [self append:[NSString stringWithFormat:@"获胜时造成伤害：%@", OBNumberRange(odds[@"dealt"])] font:detail color:secondary to:content];
        if (odds[@"received"] && odds[@"received"] != [NSNull null]) [self append:[NSString stringWithFormat:@"落败时承受伤害：%@", OBNumberRange(odds[@"received"])] font:detail color:secondary to:content];
        NSArray *scenario = [odds[@"scenario"] isKindOfClass:[NSArray class]] ? odds[@"scenario"] : @[];
        if (scenario.count == 2) {
            [self append:[NSString stringWithFormat:@"对手场面变化时的估算范围：%@–%@", OBPercentage(scenario[0]), OBPercentage(scenario[1])] font:detail color:warning to:content];
            [self append:OBString(odds[@"scenario_detail"]) font:detail color:secondary to:content];
        }
    } else {
        BOOL unavailable = [odds[@"state"] isEqualToString:@"unavailable"];
        [self append:@"战斗模拟状态" font:[NSFont systemFontOfSize:10 weight:NSFontWeightBold] color:unavailable ? warning : secondary to:content];
        [self append:OBString(odds[@"detail"]) font:detail color:unavailable ? warning : secondary to:content];
        NSArray *blockers = [odds[@"blockers"] isKindOfClass:[NSArray class]] ? odds[@"blockers"] : @[];
        for (NSString *blocker in blockers) [self append:[@"• " stringByAppendingString:blocker] font:detail color:warning to:content];
    }
    NSArray *modelled = [odds[@"modelled"] isKindOfClass:[NSArray class]] ? odds[@"modelled"] : @[];
    if (modelled.count) {
        [self append:@"已计入模拟" font:[NSFont systemFontOfSize:10 weight:NSFontWeightBold] color:secondary to:content];
        for (NSString *effect in modelled) [self append:[@"• " stringByAppendingString:effect] font:detail color:secondary to:content];
    }
    NSArray *factors = [feed[@"combat_factors"] isKindOfClass:[NSArray class]] ? feed[@"combat_factors"] : @[];
    if (factors.count) {
        [self append:@"已观察到的战斗因素" font:[NSFont systemFontOfSize:10 weight:NSFontWeightBold] color:secondary to:content];
        for (NSUInteger index = 0; index < MIN((NSUInteger)3, factors.count); index++) [self append:[@"• " stringByAppendingString:OBString(factors[index])] font:detail color:secondary to:content];
    }

    NSDictionary *opponent = [feed[@"opponent"] isKindOfClass:[NSDictionary class]] ? feed[@"opponent"] : @{};
    [self append:@"" font:detail color:secondary to:content];
    [self append:[NSString stringWithFormat:@"对手 · %@", OBString(opponent[@"name"])] font:heading color:primary to:content];
    if (opponent[@"seen_round"] && opponent[@"seen_round"] != [NSNull null]) {
        NSString *age = opponent[@"age"] && opponent[@"age"] != [NSNull null] ? [NSString stringWithFormat:@" · 距今 %@ 回合", OBString(opponent[@"age"])] : @"";
        [self append:[NSString stringWithFormat:@"最近一次可见场面 · 第 %@ 回合%@", OBString(opponent[@"seen_round"]), age] font:detail color:warning to:content];
    } else {
        [self append:@"尚无对手场面记录。" font:detail color:warning to:content];
    }
    NSArray *threat = [opponent[@"threat"] isKindOfClass:[NSArray class]] ? opponent[@"threat"] : @[];
    for (NSString *signal in threat) [self append:[@"• " stringByAppendingString:signal] font:detail color:warning to:content];

    [self append:@"" font:detail color:secondary to:content];
    [self append:@"本方场面" font:heading color:primary to:content];
    NSArray *board = [feed[@"board"] isKindOfClass:[NSArray class]] ? feed[@"board"] : @[];
    if (board.count == 0) [self append:@"尚未读取到本方随从。" font:detail color:secondary to:content];
    for (NSDictionary *minion in board) [self append:[self minionLine:minion] font:body color:primary to:content];

    if ([feed[@"phase"] isEqualToString:@"combat"]) {
        [self append:@"" font:detail color:secondary to:content];
        [self append:@"对手上次可见场面" font:heading color:primary to:content];
        NSArray *enemy = [opponent[@"board"] isKindOfClass:[NSArray class]] ? opponent[@"board"] : @[];
        for (NSDictionary *minion in enemy) [self append:[self minionLine:minion] font:body color:primary to:content];
    }
    [self append:@"" font:detail color:secondary to:content];
    [self append:[NSString stringWithFormat:@"%@\n通过菜单栏「战棋」打开设置、隐藏浮窗或退出。", OBString(feed[@"status"])] font:detail color:secondary to:content];
    [self.textView.textStorage setAttributedString:content];
}
@end

@interface AppDelegate : NSObject <NSApplicationDelegate, NSMenuDelegate>
@property(nonatomic, strong) GameOverlayPanel *panel;
@property(nonatomic, strong) OverlayContentView *content;
@property(nonatomic, strong) NSTimer *pollTimer;
@property(nonatomic, strong) NSTask *backend;
@property(nonatomic, strong) NSURL *stateURL;
@property(nonatomic, strong) NSURL *dataDirectory;
@property(nonatomic, strong) NSData *lastData;
@property(nonatomic, strong) NSStatusItem *statusItem;
@property(nonatomic, strong) NSMenu *statusMenu;
@property(nonatomic, strong) NSMenu *commandMenu;
@property(nonatomic, strong) NSWindow *settingsWindow;
@property(nonatomic, strong) NSButton *alwaysOnTopControl;
@property(nonatomic) BOOL alwaysOnTop;
@end

@implementation AppDelegate

- (NSString *)argumentNamed:(NSString *)name {
    NSArray<NSString *> *arguments = NSProcessInfo.processInfo.arguments;
    NSUInteger index = [arguments indexOfObject:name];
    return (index != NSNotFound && index + 1 < arguments.count) ? arguments[index + 1] : nil;
}

- (NSURL *)applicationDataDirectory {
    NSURL *support = [[NSFileManager defaultManager] URLsForDirectory:NSApplicationSupportDirectory
                                                              inDomains:NSUserDomainMask].firstObject;
    NSURL *directory = [support URLByAppendingPathComponent:@"OpenBattlegroundsOverlay" isDirectory:YES];
    [[NSFileManager defaultManager] createDirectoryAtURL:directory withIntermediateDirectories:YES attributes:nil error:nil];
    return directory;
}

- (void)seedCardCaches {
    NSURL *seed = [[[NSBundle mainBundle] resourceURL] URLByAppendingPathComponent:@"tracker_seed/data" isDirectory:YES];
    NSFileManager *files = NSFileManager.defaultManager;
    for (NSString *name in @[@"cards.json", @"cards.zhCN.json"]) {
        NSURL *target = [self.dataDirectory URLByAppendingPathComponent:name];
        NSURL *source = [seed URLByAppendingPathComponent:name];
        if (![files fileExistsAtPath:target.path] && [files fileExistsAtPath:source.path]) {
            [files copyItemAtURL:source toURL:target error:nil];
        }
    }
}

- (NSString *)pythonExecutable {
    NSString *specified = [self argumentNamed:@"--python"];
    if (specified.length) return specified;
    NSString *embedded = [[[NSBundle mainBundle] resourceURL] URLByAppendingPathComponent:@"python-runtime/bin/python3"].path;
    if ([[NSFileManager defaultManager] isExecutableFileAtPath:embedded]) return embedded;
    return @"/usr/bin/python3";
}

- (void)addCommandsToMenu:(NSMenu *)menu includeQuit:(BOOL)includeQuit {
    NSMenuItem *toggle = [[NSMenuItem alloc] initWithTitle:@"隐藏浮窗" action:@selector(toggleOverlay:) keyEquivalent:@"o"];
    toggle.target = self;
    toggle.tag = 1001;
    [menu addItem:toggle];
    NSMenuItem *topmost = [[NSMenuItem alloc] initWithTitle:@"在游戏上方显示" action:@selector(toggleAlwaysOnTop:) keyEquivalent:@""];
    topmost.target = self;
    topmost.tag = 1002;
    [menu addItem:topmost];
    NSMenuItem *settings = [[NSMenuItem alloc] initWithTitle:@"设置…" action:@selector(showSettings:) keyEquivalent:@","];
    settings.target = self;
    [menu addItem:settings];
    NSMenuItem *reset = [[NSMenuItem alloc] initWithTitle:@"将浮窗移到屏幕右侧" action:@selector(resetOverlayPosition:) keyEquivalent:@""];
    reset.target = self;
    [menu addItem:reset];
    if (includeQuit) {
        [menu addItem:[NSMenuItem separatorItem]];
        NSMenuItem *quit = [[NSMenuItem alloc] initWithTitle:@"退出酒馆战棋助手" action:@selector(terminate:) keyEquivalent:@"q"];
        quit.target = NSApp;
        [menu addItem:quit];
    }
}

- (void)installMenus {
    self.statusItem = [[NSStatusBar systemStatusBar] statusItemWithLength:NSVariableStatusItemLength];
    self.statusItem.button.title = @"战棋";
    self.statusItem.button.toolTip = @"酒馆战棋助手";
    self.statusMenu = [[NSMenu alloc] initWithTitle:@"酒馆战棋助手"];
    self.statusMenu.delegate = self;
    [self addCommandsToMenu:self.statusMenu includeQuit:YES];
    self.statusItem.menu = self.statusMenu;

    NSMenu *main = [[NSMenu alloc] initWithTitle:@"主菜单"];
    NSMenuItem *root = [[NSMenuItem alloc] initWithTitle:@"酒馆战棋助手" action:nil keyEquivalent:@""];
    self.commandMenu = [[NSMenu alloc] initWithTitle:@"酒馆战棋助手"];
    self.commandMenu.delegate = self;
    [self addCommandsToMenu:self.commandMenu includeQuit:YES];
    root.submenu = self.commandMenu;
    [main addItem:root];
    [NSApp setMainMenu:main];
}

- (void)menuWillOpen:(NSMenu *)menu {
    for (NSMenuItem *item in menu.itemArray) {
        if (item.tag == 1001) item.title = self.panel.visible ? @"隐藏浮窗" : @"显示浮窗";
        if (item.tag == 1002) item.state = self.alwaysOnTop ? NSControlStateValueOn : NSControlStateValueOff;
    }
}

- (void)applyAlwaysOnTop {
    self.panel.level = self.alwaysOnTop ? NSScreenSaverWindowLevel : NSFloatingWindowLevel;
    self.panel.floatingPanel = self.alwaysOnTop;
    self.panel.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary | NSWindowCollectionBehaviorStationary | NSWindowCollectionBehaviorIgnoresCycle;
    self.alwaysOnTopControl.state = self.alwaysOnTop ? NSControlStateValueOn : NSControlStateValueOff;
}

- (void)toggleOverlay:(id)sender {
    if (self.panel.visible) [self.panel orderOut:nil];
    else {
        [self.panel orderFrontRegardless];
        [NSApp activateIgnoringOtherApps:YES];
    }
}

- (void)toggleAlwaysOnTop:(id)sender {
    self.alwaysOnTop = !self.alwaysOnTop;
    [[NSUserDefaults standardUserDefaults] setBool:self.alwaysOnTop forKey:@"alwaysOnTop"];
    [self applyAlwaysOnTop];
}

- (void)resetOverlayPosition:(id)sender {
    NSScreen *targetScreen = self.panel.screen ?: NSScreen.mainScreen;
    NSRect screen = targetScreen.visibleFrame;
    NSRect frame = self.panel.frame;
    [self.panel setFrameOrigin:NSMakePoint(NSMaxX(screen) - frame.size.width - 16, NSMaxY(screen) - frame.size.height - 24)];
    [self.panel orderFrontRegardless];
}

- (void)showSettings:(id)sender {
    [NSApp activateIgnoringOtherApps:YES];
    if (!self.settingsWindow) {
        self.settingsWindow = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 390, 205)
                                                           styleMask:(NSWindowStyleMaskTitled | NSWindowStyleMaskClosable)
                                                             backing:NSBackingStoreBuffered defer:NO];
        self.settingsWindow.title = @"浮窗设置";
        self.settingsWindow.releasedWhenClosed = NO;
        NSView *content = self.settingsWindow.contentView;
        NSTextField *heading = [NSTextField labelWithString:@"酒馆战棋助手"];
        heading.font = [NSFont systemFontOfSize:16 weight:NSFontWeightSemibold];
        heading.frame = NSMakeRect(22, 158, 346, 24);
        [content addSubview:heading];
        NSTextField *description = [NSTextField wrappingLabelWithString:@"浮窗会读取本地炉石日志。可以在这里调整显示方式。"];
        description.textColor = NSColor.secondaryLabelColor;
        description.font = [NSFont systemFontOfSize:12];
        description.frame = NSMakeRect(22, 112, 346, 38);
        [content addSubview:description];
        self.alwaysOnTopControl = [NSButton checkboxWithTitle:@"在兼容的全屏游戏上方显示" target:self action:@selector(toggleAlwaysOnTop:)];
        self.alwaysOnTopControl.frame = NSMakeRect(18, 75, 350, 24);
        [content addSubview:self.alwaysOnTopControl];
        NSButton *move = [NSButton buttonWithTitle:@"移到屏幕右侧" target:self action:@selector(resetOverlayPosition:)];
        move.frame = NSMakeRect(22, 25, 145, 32);
        [content addSubview:move];
        NSButton *hide = [NSButton buttonWithTitle:@"隐藏浮窗" target:self action:@selector(toggleOverlay:)];
        hide.frame = NSMakeRect(176, 25, 105, 32);
        [content addSubview:hide];
        NSButton *quit = [NSButton buttonWithTitle:@"退出" target:NSApp action:@selector(terminate:)];
        quit.frame = NSMakeRect(291, 25, 75, 32);
        [content addSubview:quit];
    }
    [self applyAlwaysOnTop];
    [self.settingsWindow center];
    [self.settingsWindow makeKeyAndOrderFront:nil];
}

- (BOOL)applicationShouldHandleReopen:(NSApplication *)sender hasVisibleWindows:(BOOL)flag {
    if (!self.panel.visible) [self.panel orderFrontRegardless];
    [NSApp activateIgnoringOtherApps:YES];
    return YES;
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    if (![[NSUserDefaults standardUserDefaults] objectForKey:@"alwaysOnTop"])
        [[NSUserDefaults standardUserDefaults] setBool:YES forKey:@"alwaysOnTop"];
    self.alwaysOnTop = [[NSUserDefaults standardUserDefaults] boolForKey:@"alwaysOnTop"];
    NSString *projectArgument = [self argumentNamed:@"--project"];
    BOOL installed = !projectArgument.length;
    NSURL *project = installed ? [[[NSBundle mainBundle] resourceURL] URLByAppendingPathComponent:@"tracker" isDirectory:YES]
                               : [NSURL fileURLWithPath:projectArgument isDirectory:YES];
    NSString *dataArgument = [self argumentNamed:@"--data-dir"];
    self.dataDirectory = dataArgument ? [NSURL fileURLWithPath:dataArgument isDirectory:YES]
        : installed ? [self applicationDataDirectory] : [project URLByAppendingPathComponent:@"data" isDirectory:YES];
    [[NSFileManager defaultManager] createDirectoryAtURL:self.dataDirectory withIntermediateDirectories:YES attributes:nil error:nil];
    [self seedCardCaches];
    NSString *stateArgument = [self argumentNamed:@"--state-file"];
    self.stateURL = stateArgument ? [NSURL fileURLWithPath:stateArgument]
                                  : [self.dataDirectory URLByAppendingPathComponent:@"native_overlay_state.json"];

    NSRect screen = NSScreen.mainScreen.visibleFrame;
    NSSize size = NSMakeSize(408, MIN(760, screen.size.height - 42));
    NSPoint origin = NSMakePoint(NSMaxX(screen) - size.width - 16, NSMaxY(screen) - size.height - 24);
    self.panel = [[GameOverlayPanel alloc] initWithContentRect:NSMakeRect(origin.x, origin.y, size.width, size.height)
                                                      styleMask:(NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel)
                                                        backing:NSBackingStoreBuffered defer:NO];
    self.panel.hidesOnDeactivate = NO;
    self.panel.opaque = NO;
    self.panel.backgroundColor = NSColor.clearColor;
    self.panel.titleVisibility = NSWindowTitleHidden;
    self.panel.titlebarAppearsTransparent = YES;
    self.content = [[OverlayContentView alloc] initWithFrame:NSMakeRect(0, 0, size.width, size.height)];
    self.panel.contentView = self.content;
    [self applyAlwaysOnTop];
    [self installMenus];
    [self.panel orderFrontRegardless];

    [self launchBackendForProject:project];
    __weak typeof(self) weakSelf = self;
    self.pollTimer = [NSTimer scheduledTimerWithTimeInterval:0.25 repeats:YES block:^(NSTimer *timer) {
        [weakSelf pollState];
    }];
}

- (void)launchBackendForProject:(NSURL *)project {
    NSString *python = [self pythonExecutable];
    self.backend = [NSTask new];
    self.backend.executableURL = [NSURL fileURLWithPath:python];
    NSMutableArray<NSString *> *arguments = [@[ [project URLByAppendingPathComponent:@"main.py"].path, @"--native-feed", @"--locale", @"zhCN", @"--state-file", self.stateURL.path ] mutableCopy];
    NSString *log = [self argumentNamed:@"--log"];
    if (log) [arguments addObjectsFromArray:@[@"--log", log]];
    if ([NSProcessInfo.processInfo.arguments containsObject:@"--demo"]) [arguments addObject:@"--demo"];
    self.backend.arguments = arguments;
    self.backend.currentDirectoryURL = project;
    NSMutableDictionary *environment = [NSProcessInfo.processInfo.environment mutableCopy];
    environment[@"OPEN_BATTLEGROUNDS_DATA_DIR"] = self.dataDirectory.path;
    if (!environment[@"SSL_CERT_FILE"]) environment[@"SSL_CERT_FILE"] = @"/etc/ssl/cert.pem";
    environment[@"PYTHONDONTWRITEBYTECODE"] = @"1";
    environment[@"PYTHONNOUSERSITE"] = @"1";
    self.backend.environment = environment;
    self.backend.standardOutput = [NSFileHandle fileHandleWithNullDevice];
    self.backend.standardError = [NSFileHandle fileHandleWithNullDevice];
    NSError *error = nil;
    __weak typeof(self) weakSelf = self;
    self.backend.terminationHandler = ^(NSTask *task) {
        if (task.terminationStatus != 0) {
            dispatch_async(dispatch_get_main_queue(), ^{
                weakSelf.content.subtitleLabel.stringValue = @"日志读取器已退出，请重新打开助手。";
            });
        }
    };
    if (![self.backend launchAndReturnError:&error]) {
        self.content.subtitleLabel.stringValue = @"无法启动日志读取器。";
        NSLog(@"%@", error);
    }
}

- (void)pollState {
    NSData *data = [NSData dataWithContentsOfURL:self.stateURL];
    if (!data || [data isEqualToData:self.lastData]) return;
    NSError *error = nil;
    id object = [NSJSONSerialization JSONObjectWithData:data options:0 error:&error];
    if (![object isKindOfClass:[NSDictionary class]]) return;
    self.lastData = data;
    [self.content renderFeed:object];
}

- (void)applicationWillTerminate:(NSNotification *)notification {
    [self.pollTimer invalidate];
    if (self.backend.running) [self.backend terminate];
}
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSApplication *application = NSApplication.sharedApplication;
        AppDelegate *delegate = [AppDelegate new];
        application.delegate = delegate;
        [application run];
    }
    return 0;
}
