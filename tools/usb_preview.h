#pragma once
#import <Foundation/Foundation.h>

// Do not publish phone IDs or choose devices by enumeration order.
static NSString *USBReadBinding(NSString *path) {
    NSString *raw=[NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:nil];
    raw=[raw stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    NSString *uid=[raw.lowercaseString stringByReplacingOccurrencesOfString:@"-" withString:@""];
    if (uid.length!=24 && uid.length!=40) return nil;
    NSCharacterSet *invalid=[[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"] invertedSet];
    return [uid rangeOfCharacterFromSet:invalid].location==NSNotFound ? uid : nil;
}

static BOOL USBSourceMatches(NSString *sourceID,NSString *expected) {
    if (!sourceID.length || (expected.length!=24 && expected.length!=40)) return NO;
    NSString *key=[sourceID.lowercaseString stringByReplacingOccurrencesOfString:@"-" withString:@""];
    // Muxed device IDs can wrap the UDID in a prefix or suffix.
    NSString *pattern=[NSString stringWithFormat:@"(^|[^0-9a-f])%@($|[^0-9a-f])",expected];
    return [key rangeOfString:pattern options:NSRegularExpressionSearch].location!=NSNotFound;
}

// The two USB IDs whitelist sources. The actual buffers can come out of the
// opposite AVFoundation port on this Mac, including after a reconnect.
static int USBFrameRole(int width,int height) {
    int w=MIN(width,height),h=MAX(width,height);
    if (h==2556 && w>=1178 && w<=1180) return 1; // 15 Pro, padded to an even width
    if (h==2532 && w==1170) return 2;            // 12 Pro
    return 0;
}

static int USBSlot(int first,int second,int role) {
    if ((first==role)==(second==role)) return -1;
    return first==role ? 0 : 1;
}

// A missed discovery poll is not a disconnect. These times refer to a single
// capture session, never to a cached image or a previously bound device.
static BOOL USBStillListed(BOOL connected,double lastListed,double now) {
    return connected && now>=lastListed && now-lastListed<2.5;
}

static BOOL USBKeepLayer(BOOL running,BOOL active,int width,int height,double lastVerified,double now) {
    return running && active && width==0 && height==0 && lastVerified>0 &&
           now>=lastVerified && now-lastVerified<2.5;
}

static double USBRetryDelay(NSUInteger failures) {
    return 1.5*(1U<<MIN(failures,(NSUInteger)3));
}

static NSRect USBViewerFrame(NSRect screen) {
    CGFloat usableW=NSWidth(screen)*.44-12;
    CGFloat usableH=NSHeight(screen)-64;
    CGFloat phoneW=floor(MIN((usableW-24)/2,(usableH-46)*393/852));
    CGFloat w=2*phoneW+24, h=floor(phoneW*852/393)+46;
    return NSMakeRect(NSMaxX(screen)-w-10,floor(NSMidY(screen)-h/2)-10,w,h);
}
