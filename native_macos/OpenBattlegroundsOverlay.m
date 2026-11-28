#import <Cocoa/Cocoa.h>

@interface GameOverlayPanel : NSPanel
@end

@implementation GameOverlayPanel
- (BOOL)canBecomeKey { return YES; }
- (BOOL)canBecomeMain { return NO; }
@end

static const CGFloat OBPanelWidth = 346;
static const CGFloat OBPadding = 14;

static NSColor *OBColor(uint32_t rgb) {
    return [NSColor colorWithSRGBRed:((rgb >> 16) & 255) / 255.0
                               green:((rgb >> 8) & 255) / 255.0 blue:(rgb & 255) / 255.0 alpha:1];
}

static NSString *OBText(id value) {
    return [value isKindOfClass:NSString.class] ? value : @"";
}

static NSNumber *OBNumber(id value) {
    return [value isKindOfClass:NSNumber.class] ? value : nil;
}

static NSArray *OBArray(id value) {
    return [value isKindOfClass:NSArray.class] ? value : @[];
}

static NSDictionary *OBDictionary(id value) {
    return [value isKindOfClass:NSDictionary.class] ? value : @{};
}

@interface OverlaySection : NSView
@end

@implementation OverlaySection
- (BOOL)isFlipped { return YES; }
@end

static OverlaySection *OBSection(NSView *parent, NSRect frame, NSColor *fill, NSColor *border) {
    OverlaySection *section = [[OverlaySection alloc] initWithFrame:frame];
    section.wantsLayer = YES;
    section.layer.backgroundColor = fill.CGColor;
    section.layer.borderColor = border.CGColor;
    section.layer.borderWidth = border ? 1.0 : 0;
    section.layer.cornerRadius = 9;
    [parent addSubview:section];
    return section;
}

static NSTextField *OBLabel(NSString *string, NSFont *font, NSColor *color) {
    NSTextField *label = [NSTextField labelWithString:string];
    label.font = font;
    label.textColor = color;
    label.lineBreakMode = NSLineBreakByTruncatingTail;
    label.maximumNumberOfLines = 1;
    return label;
}

static CGFloat OBPlaceText(NSView *parent, NSString *text, CGFloat x, CGFloat y, CGFloat width,
                           NSFont *font, NSColor *color, NSUInteger lines) {
    NSTextField *label = OBLabel(text, font, color);
    CGFloat lineHeight = ceil(font.ascender - font.descender + font.leading) + 3;
    CGFloat height = lineHeight;
    if (lines > 1) {
        label.maximumNumberOfLines = lines;
        label.lineBreakMode = NSLineBreakByCharWrapping;
        NSMutableParagraphStyle *style = [NSMutableParagraphStyle new];
        style.lineBreakMode = label.lineBreakMode;
        NSRect textBounds = [text boundingRectWithSize:NSMakeSize(width - 4, CGFLOAT_MAX)
            options:NSStringDrawingUsesLineFragmentOrigin | NSStringDrawingUsesFontLeading
            attributes:@{NSFontAttributeName: font, NSParagraphStyleAttributeName: style}];
        height = MAX(lineHeight, MIN(lines * lineHeight, ceil(NSHeight(textBounds)) + 4));
    }
    label.frame = NSMakeRect(x, y, width, height);
    [parent addSubview:label];
    return y + height;
}

static CGFloat OBPlaceOrder(NSView *parent, NSArray<NSString *> *order, CGFloat y, CGFloat width) {
    NSFont *font = [NSFont systemFontOfSize:13 weight:NSFontWeightSemibold];
    NSDictionary *attributes = @{NSFontAttributeName: font};
    NSString *line = @"";
    for (NSString *name in order) {
        NSString *token = [name isEqualToString:order.firstObject] && !line.length ? name :
                          [@"→ " stringByAppendingString:name];
        NSString *candidate = line.length ? [NSString stringWithFormat:@"%@  %@", line, token] : token;
        if (line.length && [candidate sizeWithAttributes:attributes].width > width - 5) {
            y = OBPlaceText(parent, line, 12, y, width, font, OBColor(0xE7EDF7), 1);
            line = token;
        } else {
            line = candidate;
        }
    }
    return OBPlaceText(parent, line, 12, y, width, font, OBColor(0xE7EDF7), 1);
}

@interface CombatOddsView : OverlaySection
- (instancetype)initWithFrame:(NSRect)frame probabilities:(NSArray<NSNumber *> *)probabilities partial:(BOOL)partial;
@end

@implementation CombatOddsView

- (instancetype)initWithFrame:(NSRect)frame probabilities:(NSArray<NSNumber *> *)probabilities partial:(BOOL)partial {
    self = [super initWithFrame:frame];
    if (!self) return nil;
    CGFloat width = NSWidth(frame);
    self.wantsLayer = YES;
    self.layer.backgroundColor = OBColor(0x19232F).CGColor;
    self.layer.borderColor = OBColor(0x2D3D4F).CGColor;
    self.layer.borderWidth = 1;
    self.layer.cornerRadius = 9;
    OBPlaceText(self, @"战斗估算", 12, 10, 120,
                [NSFont systemFontOfSize:12 weight:NSFontWeightSemibold], OBColor(0xD0DFEE), 1);
    if (partial) {
        NSTextField *warning = OBLabel(@"部分机制", [NSFont systemFontOfSize:11 weight:NSFontWeightMedium], OBColor(0xFFD28D));
        warning.alignment = NSTextAlignmentRight;
        warning.frame = NSMakeRect(width - 103, 10, 91, 17);
        [self addSubview:warning];
    }

    NSArray *labels = @[@"胜", @"平", @"负"];
    NSArray *colors = @[OBColor(0x84E2B3), OBColor(0xAEBEDF), OBColor(0xFFA69E)];
    CGFloat column = (width - 24) / 3;
    OverlaySection *bar = OBSection(self, NSMakeRect(12, 88, width - 24, 5), OBColor(0x2A3644), nil);
    bar.layer.cornerRadius = 2.5;
    bar.layer.masksToBounds = YES;
    CGFloat offset = 0;
    for (NSUInteger index = 0; index < labels.count; index++) {
        CGFloat x = 12 + column * index;
        OBPlaceText(self, labels[index], x, 34, column, [NSFont systemFontOfSize:11 weight:NSFontWeightMedium], colors[index], 1);
        double fraction = probabilities[index].doubleValue;
        NSString *percentage = [NSString stringWithFormat:@"%.0f%%", fraction * 100];
        OBPlaceText(self, percentage, x, 49, column, [NSFont monospacedDigitSystemFontOfSize:23 weight:NSFontWeightBold],
                    OBColor(0xF4F7FC), 1);
        CGFloat segment = MIN(NSWidth(bar.bounds) - offset, NSWidth(bar.bounds) * fraction);
        if (segment > 0) {
            OverlaySection *fill = OBSection(bar, NSMakeRect(offset, 0, segment, 5), colors[index], nil);
            fill.layer.cornerRadius = 0;
            offset += segment;
        }
    }
    return self;
}

@end

@interface OverlayContentView : OverlaySection
@property(nonatomic) CGFloat preferredHeight;
@property(nonatomic, copy) NSDictionary *presentation;
- (void)renderFeed:(NSDictionary *)feed;
@end

@implementation OverlayContentView

- (instancetype)initWithFrame:(NSRect)frame {
    self = [super initWithFrame:frame];
    if (!self) return nil;
    self.wantsLayer = YES;
    self.layer.backgroundColor = OBColor(0x101721).CGColor;
    self.layer.borderColor = OBColor(0x364454).CGColor;
    self.layer.borderWidth = 1;
    self.layer.cornerRadius = 12;
    [self renderFeed:@{@"status": @"正在读取炉石日志…"}];
    return self;
}

- (NSDictionary *)presentationForFeed:(NSDictionary *)feed {
    NSString *phase = OBText(feed[@"phase"]);
    BOOL combat = [phase isEqualToString:@"combat"];
    BOOL recruit = [phase isEqualToString:@"recruit"];
    BOOL demo = [OBNumber(feed[@"demo"]) boolValue];
    NSString *prefix = demo ? @"演示 · " : @"";
    NSString *stage = combat ? @"战斗" : recruit ? @"招募" : @"";
    NSNumber *round = OBNumber(feed[@"round"]);
    NSString *subtitle = stage.length && round.integerValue > 0 ?
        [NSString stringWithFormat:@"%@%@ · 第 %@ 回合", prefix, stage, round] :
        stage.length ? [prefix stringByAppendingString:stage] : demo ? @"演示" : @"";
    NSMutableArray *resources = [NSMutableArray array];
    for (NSString *key in (combat ? @[@"tier", @"health", @"armor"] : @[@"tier", @"gold", @"health", @"armor"])) {
        if ((recruit || combat) && OBNumber(feed[key])) [resources addObject:@[key, feed[key]]];
    }
    NSMutableDictionary *view = [@{@"phase": phase, @"subtitle": subtitle, @"resources": resources} mutableCopy];
    NSString *issue = OBText(feed[@"tracking_issue"]);
    if (issue.length) {
        view[@"resources"] = @[];
        view[@"status"] = issue;
        view[@"warning"] = @YES;
        return view;
    }
    if (!recruit && !combat) {
        NSString *status = OBText(feed[@"status"]);
        view[@"status"] = [status hasPrefix:@"已连接"] ? @"等待进入酒馆战棋" :
                           status.length ? status : @"等待炉石日志";
        return view;
    }

    if (combat) {
        NSDictionary *odds = OBDictionary(feed[@"odds"]);
        NSString *state = OBText(odds[@"state"]);
        NSNumber *win = OBNumber(odds[@"win"]), *tie = OBNumber(odds[@"tie"]), *loss = OBNumber(odds[@"loss"]);
        if ([state isEqualToString:@"ready"] && win && tie && loss) {
            view[@"probabilities"] = @[win, tie, loss];
            view[@"partial"] = @([OBNumber(odds[@"baseline"]) boolValue]);
        } else {
            view[@"status"] = [state isEqualToString:@"calculating"] ? @"正在估算战斗结果…" :
                              [state isEqualToString:@"unavailable"] ? @"本轮暂无可靠估算" : @"等待读取双方场面";
        }
        return view;
    }

    NSDictionary *advisor = OBDictionary(feed[@"advisor"]);
    NSString *goal = OBText(advisor[@"goal"]);
    NSArray *plans = OBArray(advisor[@"plans"]);
    NSDictionary *main = OBDictionary(plans.firstObject);
    NSArray *steps = OBArray(main[@"steps"]);
    NSString *action = OBText(steps.firstObject);
    NSString *notice = OBText(advisor[@"notice"]);
    NSString *evidence = OBText(advisor[@"evidence"]);
    if (evidence.length) view[@"evidence"] = evidence;
    NSArray *heroStats = OBArray(advisor[@"hero_stats"]);
    if (heroStats.count) view[@"heroes"] = heroStats;
    if (action.length) {
        view[@"action"] = action;
        view[@"reason"] = OBText(main[@"reason"]);
        if (steps.count > 1) view[@"followup"] = [[steps subarrayWithRange:NSMakeRange(1, steps.count - 1)] componentsJoinedByString:@" → "];
        for (NSUInteger i = 1; i < plans.count; i++) {
            NSDictionary *proposal = OBDictionary(plans[i]);
            NSString *alt = OBText(OBArray(proposal[@"steps"]).firstObject);
            if (alt.length && ![alt isEqualToString:action]) {
                view[@"alternative"] = alt;
                break;
            }
        }
    } else if ([goal isEqualToString:@"日志已暂停"]) {
        view[@"status"] = @"日志已暂停，请重启炉石";
    } else if ([goal isEqualToString:@"特殊酒馆"]) {
        view[@"status"] = @"特殊酒馆 · 暂无普通金币建议";
    } else if ([goal isEqualToString:@"读取局面"]) {
        view[@"status"] = @"等待读取金币和商店";
    } else if ([goal isEqualToString:@"选择英雄"]) {
        view[@"status"] = @"选择英雄 · 当前样本不足";
    } else if ([goal isEqualToString:@"选择牌/效果"]) {
        view[@"status"] = [NSString stringWithFormat:@"%@ · 暂无推荐", goal];
    } else {
        view[@"status"] = [notice containsString:@"商店来源尚未确认"] ? @"等待读取商店" : @"当前暂无操作建议";
    }
    if ([goal hasPrefix:@"保血"]) view[@"priority"] = @"保血优先";

    NSDictionary *direction = OBDictionary(OBArray(advisor[@"directions"]).firstObject);
    if (OBText(direction[@"title"]).length) {
        view[@"direction"] = OBText(direction[@"title"]);
        if ([OBNumber(direction[@"sample"]) integerValue] > 0) {
            view[@"guideAdvice"] = OBText(direction[@"advice"]);
            view[@"routeSample"] = [NSString stringWithFormat:@"终局样本 %@ 条", direction[@"sample"]];
        }
        NSString *needed = OBText(direction[@"needed"]), *available = OBText(direction[@"available"]);
        if (needed.length) view[@"target"] = [@"后续找  " stringByAppendingString:needed];
        else if (available.length) view[@"target"] = [@"商店可拿  " stringByAppendingString:available];
        else if (direction[@"needed"]) view[@"target"] = @"核心已到手";
    }
    NSDictionary *position = OBDictionary(feed[@"positioning"]);
    NSArray *order = OBArray(position[@"order"]);
    if (order.count) view[@"position"] = order;
    return view;
}

- (CGFloat)renderAction:(NSDictionary *)view atY:(CGFloat)y width:(CGFloat)width {
    NSString *action = OBText(view[@"action"]);
    if (!action.length) {
        return OBPlaceText(self, OBText(view[@"status"]), OBPadding, y, width,
                           [NSFont systemFontOfSize:13 weight:NSFontWeightMedium],
                           OBColor([view[@"warning"] boolValue] ? 0xFFD28D : 0xB9C6D5), 2);
    }
    OverlaySection *box = OBSection(self, NSMakeRect(OBPadding, y, width, 1), OBColor(0x23251F), OBColor(0x635133));
    CGFloat inner = width - 24;
    CGFloat row = OBPlaceText(box, @"下一步", 12, 10, 95, [NSFont systemFontOfSize:12 weight:NSFontWeightSemibold],
                              OBColor(0xEFD099), 1);
    NSString *priority = OBText(view[@"priority"]);
    if (priority.length) {
        NSTextField *label = OBLabel(priority, [NSFont systemFontOfSize:11 weight:NSFontWeightSemibold], OBColor(0xFFB6A7));
        label.alignment = NSTextAlignmentRight;
        label.frame = NSMakeRect(width - 102, 10, 90, 17);
        [box addSubview:label];
    }
    row = OBPlaceText(box, action, 12, row + 2, inner, [NSFont systemFontOfSize:22 weight:NSFontWeightBold],
                      OBColor(0xFFF1CF), 2);
    for (NSString *key in @[@"reason", @"followup"]) {
        NSString *value = OBText(view[key]);
        if (!value.length) continue;
        BOOL followup = [key isEqualToString:@"followup"];
        if (followup) value = [@"然后  " stringByAppendingString:value];
        row = OBPlaceText(box, value, 12, row + (followup ? 6 : 3), inner,
                          [NSFont systemFontOfSize:12 weight:followup ? NSFontWeightMedium : NSFontWeightRegular],
                          OBColor(followup ? 0xF0DAC0 : 0xD7D3C6), 2);
    }
    [box setFrameSize:NSMakeSize(width, row + 11)];
    y += NSHeight(box.frame);
    NSString *alternative = OBText(view[@"alternative"]);
    if (alternative.length) {
        y = OBPlaceText(self, [@"备选  " stringByAppendingString:alternative], OBPadding, y + 9, width,
                        [NSFont systemFontOfSize:12 weight:NSFontWeightMedium], OBColor(0xBAC9DA), 2);
    }
    return y;
}

- (void)renderFeed:(NSDictionary *)feed {
    NSDictionary *view = [self presentationForFeed:feed];
    if ([view isEqualToDictionary:self.presentation]) return;
    self.presentation = view;
    self.subviews = @[];
    CGFloat width = NSWidth(self.bounds) - 2 * OBPadding;
    CGFloat y = 11;
    OBPlaceText(self, @"酒馆战棋助手", OBPadding, y, 130, [NSFont systemFontOfSize:12 weight:NSFontWeightSemibold],
                OBColor(0xEDF1F7), 1);
    NSTextField *subtitle = OBLabel(OBText(view[@"subtitle"]), [NSFont systemFontOfSize:11 weight:NSFontWeightMedium], OBColor(0xA6B9CC));
    subtitle.alignment = NSTextAlignmentRight;
    subtitle.frame = NSMakeRect(OBPadding + 132, y, width - 132, 18);
    [self addSubview:subtitle];
    y += 24;

    NSArray *resources = view[@"resources"];
    if (resources.count) {
        NSDictionary *names = @{@"tier": @"酒馆", @"gold": @"金币", @"health": @"生命", @"armor": @"护甲"};
        OverlaySection *row = OBSection(self, NSMakeRect(OBPadding, y, width, 31), OBColor(0x1B2532), nil);
        CGFloat column = width / resources.count;
        for (NSUInteger i = 0; i < resources.count; i++) {
            NSArray *resource = resources[i];
            NSString *key = resource[0];
            NSString *value = [key isEqualToString:@"tier"] ? [NSString stringWithFormat:@"%@ 本", resource[1]] : [resource[1] stringValue];
            NSColor *valueColor = [key isEqualToString:@"gold"] ? OBColor(0xFFD390) : OBColor(0xE5ECF8);
            NSMutableAttributedString *text = [[NSMutableAttributedString alloc] initWithString:[names[key] stringByAppendingString:@" "] attributes:@{
                NSFontAttributeName: [NSFont systemFontOfSize:10 weight:NSFontWeightMedium], NSForegroundColorAttributeName: OBColor(0xAAB8CA)}];
            [text appendAttributedString:[[NSAttributedString alloc] initWithString:value attributes:@{
                NSFontAttributeName: [NSFont monospacedDigitSystemFontOfSize:15 weight:NSFontWeightSemibold], NSForegroundColorAttributeName: valueColor}]];
            NSTextField *label = OBLabel(@"", [NSFont systemFontOfSize:12], valueColor);
            label.attributedStringValue = text;
            label.alignment = NSTextAlignmentCenter;
            label.frame = NSMakeRect(column * i + 2, 6, column - 4, 20);
            [row addSubview:label];
        }
        y += 41;
    }

    NSArray *probabilities = view[@"probabilities"];
    if (probabilities.count) {
        [self addSubview:[[CombatOddsView alloc] initWithFrame:NSMakeRect(OBPadding, y, width, 106)
                                               probabilities:probabilities partial:[view[@"partial"] boolValue]]];
        y += 106;
    } else {
        y = [self renderAction:view atY:y width:width];
    }

    NSArray *heroes = OBArray(view[@"heroes"]);
    NSString *evidence = OBText(view[@"evidence"]);
    if (evidence.length) {
        y = OBPlaceText(self, evidence, OBPadding, y + 8, width, [NSFont systemFontOfSize:11 weight:NSFontWeightMedium],
                        OBColor(0xA9BDD1), 2);
    }
    for (NSUInteger index = 0; index < MIN(heroes.count, (NSUInteger)5); index++) {
        NSDictionary *hero = OBDictionary(heroes[index]);
        y = OBPlaceText(self, OBText(hero[@"name"]), OBPadding, y + 6, width,
                        [NSFont systemFontOfSize:13 weight:NSFontWeightSemibold], OBColor(0xE7EDF7), 1);
        y = OBPlaceText(self, OBText(hero[@"text"]), OBPadding, y, width, [NSFont systemFontOfSize:11],
                        OBColor(0xBDDFE8), 2);
    }
    for (NSString *key in @[@"direction", @"position"]) {
        if (!view[key]) continue;
        BOOL direction = [key isEqualToString:@"direction"];
        NSString *label = direction ? @"阵容方向" : @"站位 · 从左到右";
        OverlaySection *box = OBSection(self, NSMakeRect(OBPadding, y + 10, width, 1), OBColor(0x19232F), OBColor(0x2D3D4F));
        CGFloat inner = width - 24;
        CGFloat row = OBPlaceText(box, label, 12, 9, inner, [NSFont systemFontOfSize:11 weight:NSFontWeightSemibold],
                                  OBColor(0xA9BDD1), 1);
        row = direction ? OBPlaceText(box, view[key], 12, row + 1, inner,
                                      [NSFont systemFontOfSize:14 weight:NSFontWeightSemibold], OBColor(0xE7EDF7), 2)
                        : OBPlaceOrder(box, view[key], row + 1, inner);
        if (direction && OBText(view[@"guideAdvice"]).length) {
            row = OBPlaceText(box, view[@"guideAdvice"], 12, row + 3, inner, [NSFont systemFontOfSize:11],
                              OBColor(0xBDCFDF), 2);
        }
        if (direction && OBText(view[@"routeSample"]).length) {
            row = OBPlaceText(box, view[@"routeSample"], 12, row + 2, inner, [NSFont systemFontOfSize:10],
                              OBColor(0xA9BDD1), 1);
        }
        NSString *target = OBText(view[@"target"]);
        if (direction && target.length) {
            row = OBPlaceText(box, target, 12, row + 2, inner, [NSFont systemFontOfSize:12 weight:NSFontWeightMedium],
                              OBColor(0xBDDFE8), 2);
        }
        [box setFrameSize:NSMakeSize(width, row + 9)];
        y = NSMaxY(box.frame);
    }
    self.preferredHeight = ceil(y + 13);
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
@property(nonatomic, copy) NSDictionary *lastFeed;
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
    NSMenuItem *study = [[NSMenuItem alloc] initWithTitle:@"学习状态…" action:@selector(showLearning:) keyEquivalent:@""];
    study.target = self;
    [menu addItem:study];
    NSMenuItem *source = [[NSMenuItem alloc] initWithTitle:@"打开当前推荐出处" action:@selector(openRecommendationSource:) keyEquivalent:@""];
    source.target = self;
    [menu addItem:source];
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

- (void)openRecommendationSource:(id)sender {
    NSDictionary *advisor = OBDictionary(self.lastFeed[@"advisor"]);
    NSString *source = OBText(advisor[@"evidence_url"]);
    if (!source.length && [OBText(advisor[@"evidence"]) isEqualToString:@"公开批量对局校准"]) {
        [self showLearning:sender];
        return;
    }
    if (!source.length) source = OBText(OBDictionary(OBArray(advisor[@"directions"]).firstObject)[@"source_url"]);
    NSURL *url = source.length ? [NSURL URLWithString:source] : nil;
    if ([url.scheme isEqualToString:@"https"] && url.host.length) {
        [NSWorkspace.sharedWorkspace openURL:url];
    } else {
        [self showLearning:sender];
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

- (void)fitPanelToContent {
    NSRect frame = self.panel.frame;
    CGFloat height = self.content.preferredHeight;
    if (height == NSHeight(frame)) return;
    NSScreen *screen = self.panel.screen ?: NSScreen.mainScreen;
    CGFloat top = NSMaxY(frame);
    if (screen) top = MIN(NSMaxY(screen.visibleFrame), MAX(top, NSMinY(screen.visibleFrame) + height));
    frame.origin.y = top - height;
    frame.size.height = height;
    [self.panel setFrame:frame display:YES];
}

- (void)showLearning:(id)sender {
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"棋谱学习";
    NSArray *reports = OBArray(self.lastFeed[@"learning"]);
    NSMutableArray<NSString *> *lines = [NSMutableArray array];
    NSDictionary *regions = @{@"cn": @"国服", @"na": @"美服", @"eu": @"欧服", @"ap": @"亚服",
                              @"international": @"外服汇总", @"unknown": @"服务器未标记"};
    for (NSDictionary *report in reports) {
        NSString *mode = [report[@"mode"] isEqual:@"duos"] ? @"双打" : @"单排";
        NSString *region = regions[OBText(report[@"region"])] ?: @"服务器未标记";
        NSString *bracket = OBText(report[@"bracket"]);
        if (bracket.length && ![bracket isEqualToString:@"all"]) {
            region = [region stringByAppendingFormat:@" %@", bracket];
        }
        NSString *status = OBText(report[@"status"]);
        NSString *summary = [status isEqualToString:@"validated"] ? @"留出对局验证通过" :
                            [status isEqualToString:@"baseline"] ? @"沿用规则排序" : @"样本收集中";
        [lines addObject:[NSString stringWithFormat:@"公开棋谱 · %@ · %@ · %@", report[@"ruleset"], region, mode]];
        [lines addObject:[NSString stringWithFormat:@"%@ · %@ 局 · %@ 步可比较", summary,
                          report[@"matches"], report[@"actions"] ?: @0]];
        [lines addObject:[NSString stringWithFormat:@"可用独立对局 %@ / 至少 %@ 局",
                          report[@"eligible_matches"] ?: @0, report[@"required"] ?: @1000]];
        if (report[@"test_matches"]) {
            [lines addObject:[NSString stringWithFormat:@"训练 %@ 局 · 留出 %@ 局 · 复现 %@ 项",
                              report[@"train_matches"], report[@"test_matches"], report[@"comparisons"]]];
        }
    }
    alert.informativeText = lines.count ? [lines componentsJoinedByString:@"\n"] :
        @"当前无通过验证的批量棋谱。逐步校准需要可比较的候选操作、完整名次和至少 1,000 局独立对局。";
    [alert addButtonWithTitle:@"关闭"];
    [NSApp activateIgnoringOtherApps:YES];
    [alert runModal];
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
    NSSize size = NSMakeSize(OBPanelWidth, 70);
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
    [self fitPanelToContent];
    [self applyAlwaysOnTop];
    [self installMenus];
    [self.panel orderFrontRegardless];

    [self launchBackendForProject:project];
    __weak typeof(self) weakSelf = self;
    self.pollTimer = [NSTimer timerWithTimeInterval:0.10 repeats:YES block:^(NSTimer *timer) {
        [weakSelf pollState];
    }];
    [NSRunLoop.mainRunLoop addTimer:self.pollTimer forMode:NSRunLoopCommonModes];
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
                [weakSelf.content renderFeed:@{@"status": @"日志读取器已退出，请重新打开助手。"}];
                [weakSelf fitPanelToContent];
            });
        }
    };
    if (![self.backend launchAndReturnError:&error]) {
        [self.content renderFeed:@{@"status": @"无法启动日志读取器。"}];
        [self fitPanelToContent];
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
    self.lastFeed = object;
    [self.content renderFeed:object];
    [self fitPanelToContent];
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
