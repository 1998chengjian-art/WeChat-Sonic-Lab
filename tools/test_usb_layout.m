// Run locally with clang -framework Foundation tools/test_usb_layout.m -o <tempfile>.
#import "usb_preview.h"
#include <assert.h>

int main(void) {
    @autoreleasepool {
        int a=USBFrameRole(1180,2556), b=USBFrameRole(1170,2532);
        assert(a==1 && b==2);
        assert(USBFrameRole(2556,1178)==a && USBFrameRole(2532,1170)==b);
        assert(USBFrameRole(0,0)==0 && USBFrameRole(1280,720)==0);
        // Observed first launch and the inverse after the next USB session.
        assert(USBSlot(b,a,1)==1 && USBSlot(b,a,2)==0);
        assert(USBSlot(a,b,1)==0 && USBSlot(a,b,2)==1);
        assert(USBSlot(a,a,1)==-1 && USBSlot(b,b,2)==-1);
        assert(USBSlot(0,a,2)==-1 && USBSlot(b,0,2)==0);
        // Three short missed polls must not dismantle an otherwise live feed.
        for (int i=1;i<=3;i++) {
            assert(USBStillListed(YES,5,5+i*.75));
            assert(USBKeepLayer(YES,YES,0,0,5,5+i*.75));
        }
        assert(!USBStillListed(NO,5,5.1));
        assert(!USBStillListed(YES,5,7.51));
        assert(!USBKeepLayer(YES,YES,0,0,5,7.51));
        assert(!USBKeepLayer(NO,YES,0,0,5,5.1));
        assert(!USBKeepLayer(YES,NO,0,0,5,5.1));
        assert(!USBKeepLayer(YES,YES,0,0,0,0.5));
        assert(!USBKeepLayer(YES,YES,1280,720,5,5.1));
        assert(!USBKeepLayer(YES,YES,1170,2532,5,5.1));
        assert(USBRetryDelay(0)==1.5 && USBRetryDelay(1)==3);
        assert(USBRetryDelay(2)==6 && USBRetryDelay(3)==12);
        assert(USBRetryDelay(100)==12);
        assert(!USBSourceMatches(@"0", @"0"));
        assert(USBReadBinding(@"/dev/null")==nil);
        NSRect screen=NSMakeRect(32,0,2016,1255);
        assert(NSMinX(USBViewerFrame(screen))>NSMinX(screen)+.56*NSWidth(screen));
        puts("USB mapping checks OK");
    }
    return 0;
}
