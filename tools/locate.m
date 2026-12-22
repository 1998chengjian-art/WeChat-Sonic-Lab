#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
// Inspect only the requested rectangle. Return coordinates of allowlisted labels.
int main(int argc, const char * argv[]) { @autoreleasepool {
    if(argc < 6)return 2;
    NSData *screen = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
    VNImageRequestHandler *h=[[VNImageRequestHandler alloc] initWithData:screen options:@{}];
    VNRecognizeTextRequest *r=[VNRecognizeTextRequest new];
    r.recognitionLevel=VNRequestTextRecognitionLevelAccurate;
    r.recognitionLanguages=@[@"zh-Hans",@"en-US"];
    r.usesLanguageCorrection=NO;
    double x=atof(argv[1]), y=atof(argv[2]), w=atof(argv[3]), height=atof(argv[4]);
    r.regionOfInterest=CGRectMake(x,1-y-height,w,height);
    NSError *error=nil;
    if (![h performRequests:@[r] error:&error])return 3;
    for (VNRecognizedTextObservation *v in r.results){
        NSString *s=[v topCandidates:1].firstObject.string;
        NSString *q=[s stringByReplacingOccurrencesOfString:@" " withString:@""];
        for (int i=5;i<argc;i++){
            if([q hasSuffix:@"搜索"] && q.length <= 4)q=@"搜索";
            if([q isEqualToString:[NSString stringWithUTF8String:argv[i]]]){
                printf("%d %.5f %.5f\n",i-5,x+w*CGRectGetMidX(v.boundingBox),y+height*(1-CGRectGetMidY(v.boundingBox)));
            }
        }
    }
} return 0;}
