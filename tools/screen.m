#import <AppKit/AppKit.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreMediaIO/CMIOHardware.h>
#import <QuartzCore/QuartzCore.h>
#import "usb_preview.h"

// One video-only input per bound iPhone. No recorder, control endpoint or Sonic session.
@interface PhonePreview : NSView
@property BOOL second;
@property (strong) NSTextField *header;
@property (strong) NSTextField *message;
@property (strong) NSView *display;
@property (strong) AVCaptureVideoPreviewLayer *layerVideo;
- (void)present:(AVCaptureVideoPreviewLayer *)layer message:(NSString *)message;
@end

@implementation PhonePreview
- (instancetype)initWithRoleB:(BOOL)second {
    if (!(self=[super initWithFrame:NSZeroRect])) return nil;
    self.second=second;
    self.header=[NSTextField labelWithString:second ? @"B  ·  iPhone 12 Pro    接收端" : @"A  ·  iPhone 15 Pro    发送端"];
    self.header.alignment=NSTextAlignmentCenter;
    self.header.font=[NSFont systemFontOfSize:14 weight:NSFontWeightSemibold];
    self.header.textColor=second ? [NSColor colorWithRed:.56 green:.78 blue:1 alpha:1]
                                 : [NSColor colorWithRed:.42 green:.91 blue:.79 alpha:1];
    self.display=[NSView new];
    self.display.wantsLayer=YES;
    self.display.layer.backgroundColor=NSColor.blackColor.CGColor;
    self.message=[NSTextField wrappingLabelWithString:@"等待 USB 画面"];
    self.message.alignment=NSTextAlignmentCenter;
    self.message.textColor=NSColor.whiteColor;
    [self addSubview:self.header];
    [self addSubview:self.display];
    [self addSubview:self.message];
    return self;
}
- (void)layout {
    [super layout];
    CGFloat w=NSWidth(self.bounds),h=MAX(0,NSHeight(self.bounds)-38);
    self.header.frame=NSMakeRect(0,h+8,w,20);
    self.message.frame=NSMakeRect(12,MAX(0,h/2-36),MAX(0,w-24),72);
    self.display.frame=NSMakeRect(0,0,w,h);
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    self.layerVideo.frame=self.display.bounds;
    [CATransaction commit];
}
- (void)present:(AVCaptureVideoPreviewLayer *)layer message:(NSString *)message {
    self.message.stringValue=message;
    self.message.hidden=(layer!=nil);
    if (self.layerVideo==layer) return;
    if (self.layerVideo.superlayer==self.display.layer) [self.layerVideo removeFromSuperlayer];
    self.layerVideo=layer;
    if (layer) {
        [self.display.layer addSublayer:layer];
        layer.frame=self.display.bounds;
    }
    [self setNeedsLayout:YES];
}
@end

@interface USBFeed:NSObject
@property (copy) NSString *state;
@property (strong) AVCaptureSession *session;
@property (strong) AVCaptureVideoPreviewLayer *layerVideo;
@property (strong) dispatch_queue_t sessionQueue;
@property (strong) AVCaptureDevice *source;
@property (copy) NSString *binding;
@property BOOL starting;
@property BOOL stopping;
@property double startedAt, lastListed, lastVerified, retryAt;
@property NSUInteger failures;
@property CMVideoDimensions verifiedSize, displaySize;
- (void)resetWithMessage:(NSString *)message;
- (void)refresh:(NSArray<AVCaptureDevice *> *)devices binding:(NSString *)expected;
- (CMVideoDimensions)dimensions;
@end

@implementation USBFeed
- (instancetype)init {
    if (!(self=[super init])) return nil;
    self.sessionQueue=dispatch_queue_create("org.wxlab.usbpreview.session",DISPATCH_QUEUE_SERIAL);
    return self;
}
- (CMVideoDimensions)dimensions {
    if (!self.starting && self.session.isRunning) {
        for (AVCaptureInput *input in self.session.inputs) {
            for (AVCaptureInputPort *port in input.ports) {
                CMFormatDescriptionRef format=port.formatDescription;
                if ([port.mediaType isEqual:AVMediaTypeVideo] && format)
                    return CMVideoFormatDescriptionGetDimensions(format);
            }
        }
    }
    return (CMVideoDimensions){0,0};
}
- (void)resetWithMessage:(NSString *)message {
    self.state=message;
    [self.layerVideo removeFromSuperlayer];
    self.layerVideo=nil;
    self.source=nil;
    self.lastVerified=0;
    self.verifiedSize=self.displaySize=(CMVideoDimensions){0,0};
    self.starting=NO;
    AVCaptureSession *old=self.session;
    self.session=nil;
    if (old) {
        self.stopping=YES;
        dispatch_async(self.sessionQueue,^{
            [old stopRunning];
            dispatch_async(dispatch_get_main_queue(),^{ self.stopping=NO; });
        });
    }
}
- (void)retryWithMessage:(NSString *)message {
    [self resetWithMessage:message];
    double delay=USBRetryDelay(self.failures);
    self.retryAt=CACurrentMediaTime()+delay;
    self.failures=MIN(self.failures+1,(NSUInteger)3);
    NSLog(@"USB preview retry in %.1fs (%@)",delay,message);
}
- (void)refresh:(NSArray<AVCaptureDevice *> *)devices binding:(NSString *)expected {
    double now=CACurrentMediaTime();
    if (![expected isEqualToString:self.binding]) {
        [self resetWithMessage:@"正在核对设备绑定"];
        self.binding=expected;
        self.retryAt=0;
        self.failures=0;
    }
    AVCaptureDevice *dev=nil;
    for (AVCaptureDevice *candidate in devices) {
        if (!USBSourceMatches(candidate.uniqueID,expected)) continue;
        if (dev) {
            [self resetWithMessage:@"检测到多个匹配的视频源，请检查 USB 连接"];
            return;
        }
        dev=candidate;
    }
    if (dev) self.lastListed=now;
    if (!dev && !(self.session && USBStillListed(self.source.isConnected,self.lastListed,now))) {
        [self resetWithMessage:@"请用数据线连接对应的 iPhone，解锁并信任这台 Mac"];
        return;
    }
    if (self.session) {
        if ((dev && ![dev.uniqueID isEqualToString:self.source.uniqueID]) || !self.source.isConnected) {
            [self retryWithMessage:@"视频源已断开，正在重新连接"];
            return;
        }
        if (self.starting) {
            if (now-self.startedAt>15)
                [self retryWithMessage:@"启动超时，请检查解锁与预览权限"];
            return;
        }
        CMVideoDimensions size=self.dimensions;
        BOOL active=self.layerVideo.connection.isActive;
        if (active && USBFrameRole(size.width,size.height)) {
            self.lastVerified=now;
            self.verifiedSize=self.displaySize=size;
            if (now-self.startedAt>5) self.failures=0;
            return;
        }
        // Keep the live layer only for a briefly absent format description.
        // A different nonempty format must never inherit the previous role.
        if (USBKeepLayer(self.session.isRunning,active,size.width,size.height,self.lastVerified,now)) {
            self.displaySize=self.verifiedSize;
            return;
        }
        self.displaySize=(CMVideoDimensions){0,0};
        self.state=@"正在核对手机屏幕尺寸…";
        if (size.width || size.height) self.verifiedSize=(CMVideoDimensions){0,0};
        double anchor=self.lastVerified ?: self.startedAt;
        if (now-anchor>(self.lastVerified ? 2.5 : 10))
            [self retryWithMessage:@"此路画面中断，正在重新连接"];
        return;
    }
    if (self.stopping || now<self.retryAt || !dev) return;
    [self resetWithMessage:@"正在连接 iPhone 屏幕…"];
    AVAuthorizationStatus access=[AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo];
    if (access==AVAuthorizationStatusDenied || access==AVAuthorizationStatusRestricted) {
        self.state=@"请检查系统设置 → 隐私与安全性 → 相机中的 USB 预览权限";
        return;
    }
    NSError *error=nil;
    AVCaptureDeviceInput *input=[AVCaptureDeviceInput deviceInputWithDevice:dev error:&error];
    AVCaptureSession *session=[AVCaptureSession new];
    if (!input || ![session canAddInput:input]) {
        [self retryWithMessage:@"请检查手机解锁状态、USB 预览权限和其他投屏程序"];
        return;
    }
    for (AVCaptureInputPort *port in input.ports) {
        if ([port.mediaType isEqual:AVMediaTypeAudio]) port.enabled=NO;
    }
    [session addInput:input];
    self.layerVideo=[AVCaptureVideoPreviewLayer layerWithSession:session];
    self.layerVideo.videoGravity=AVLayerVideoGravityResizeAspect;
    self.session=session;
    self.source=dev;
    self.startedAt=now;
    self.starting=YES;
    // Starting the second phone must not block drawing or moving the window.
    dispatch_async(self.sessionQueue,^{
        [session startRunning];
        dispatch_async(dispatch_get_main_queue(),^{
            if (self.session!=session) return;
            self.starting=NO;
            if (session.isRunning) self.state=@"正在核对手机屏幕尺寸…";
            else [self retryWithMessage:@"USB 画面已中断，正在等待重连"];

        });
    });
}
@end

@interface Viewer:NSObject <NSApplicationDelegate>
@property (strong) NSWindow *window;
@property (strong) NSArray<USBFeed *> *feeds;
@property (copy) NSString *lastStatus;
@property (strong) PhonePreview *phoneA;
@property (strong) PhonePreview *phoneB;
@end
@implementation Viewer
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    UInt32 enabled=1;
    CMIOObjectPropertyAddress addr={kCMIOHardwarePropertyAllowScreenCaptureDevices,kCMIOObjectPropertyScopeGlobal,kCMIOObjectPropertyElementMain};
    CMIOObjectSetPropertyData(kCMIOObjectSystemObject,&addr,0,NULL,sizeof(enabled),&enabled);
    NSRect frame=USBViewerFrame(NSScreen.mainScreen.visibleFrame);
    self.window=[[NSWindow alloc] initWithContentRect:frame
        styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable|NSWindowStyleMaskMiniaturizable backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"WeChat Lab USB  ·  双机投屏";
    self.window.releasedWhenClosed=NO;
    self.window.contentMinSize=NSMakeSize(444,300);
    self.window.backgroundColor=[NSColor colorWithRed:.04 green:.10 blue:.15 alpha:1];
    self.feeds=@[[USBFeed new],[USBFeed new]];
    self.phoneA=[[PhonePreview alloc] initWithRoleB:NO];
    self.phoneB=[[PhonePreview alloc] initWithRoleB:YES];
    NSView *host=self.window.contentView;
    for (PhonePreview *p in @[self.phoneA,self.phoneB]) {
        p.translatesAutoresizingMaskIntoConstraints=NO;
        [host addSubview:p];
        [NSLayoutConstraint activateConstraints:@[
            [p.topAnchor constraintEqualToAnchor:host.topAnchor],
            [p.bottomAnchor constraintEqualToAnchor:host.bottomAnchor constant:-8],
        ]];
    }
    [NSLayoutConstraint activateConstraints:@[
        [self.phoneA.leadingAnchor constraintEqualToAnchor:host.leadingAnchor constant:8],
        [self.phoneA.widthAnchor constraintEqualToAnchor:self.phoneB.widthAnchor],
        [self.phoneA.trailingAnchor constraintEqualToAnchor:self.phoneB.leadingAnchor constant:-8],
        [self.phoneB.trailingAnchor constraintEqualToAnchor:host.trailingAnchor constant:-8],
    ]];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    [NSTimer scheduledTimerWithTimeInterval:0.75 repeats:YES block:^(NSTimer *t){[self refresh];}];
    [self refresh];
}
- (void)refresh {
    NSString *root=[NSHomeDirectory() stringByAppendingPathComponent:@"Documents/WeChat-Sonic-Lab/private"];
    NSString *a=USBReadBinding([root stringByAppendingPathComponent:@"phone"]);
    NSString *b=USBReadBinding([root stringByAppendingPathComponent:@"phone-b"]);
    if (a && [a isEqualToString:b]) {
        for (USBFeed *feed in self.feeds) [feed resetWithMessage:@"设备绑定重复"];
        [self.phoneA present:nil message:@"设备绑定重复，请核对 A 和 B"];
        [self.phoneB present:nil message:@"设备绑定重复，请核对 A 和 B"];
        return;
    }
    // Only the two approved muxed USB sources are eligible. No Mac camera.
    NSArray *sources=[AVCaptureDevice devicesWithMediaType:AVMediaTypeMuxed];
    if (a) [self.feeds[0] refresh:sources binding:a];
    else [self.feeds[0] resetWithMessage:@"请先核对 A 机的绑定"];
    if (b) [self.feeds[1] refresh:sources binding:b];
    else [self.feeds[1] resetWithMessage:@"请先核对 B 机的绑定"];

    CMVideoDimensions x=self.feeds[0].displaySize,y=self.feeds[1].displaySize;
    int first=USBFrameRole(x.width,x.height),second=USBFrameRole(y.width,y.height);
    int left=USBSlot(first,second,1),right=USBSlot(first,second,2);
    NSString *status=[NSString stringWithFormat:@"USB feeds %dx%d %dx%d | left A=%d right B=%d",x.width,x.height,y.width,y.height,left,right];
    if (![status isEqualToString:self.lastStatus]) {
        self.lastStatus=status;
        NSLog(@"%@",status);
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    for (int i=0;i<2;++i) {
        int slot=i ? right : left;
        PhonePreview *panel=i ? self.phoneB : self.phoneA;
        NSString *message=@"画面无法唯一匹配，请核对两台手机型号和连接";
        if (slot<0 && (!x.width || !y.width)) {
            int missing=(!x.width && !y.width) ? i : (x.width ? 1 : 0);
            message=self.feeds[missing].state ?: @"等待手机连接";
        }
        [panel present:slot<0 ? nil : self.feeds[slot].layerVideo message:message];
    }
    [CATransaction commit];
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app{return YES;}
@end
int main(void) {
    @autoreleasepool {
        NSApplication *app=[NSApplication sharedApplication];
        __attribute__((objc_precise_lifetime)) Viewer *viewer=[Viewer new];
        app.delegate=viewer;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app run];
    }
    return 0;
}
