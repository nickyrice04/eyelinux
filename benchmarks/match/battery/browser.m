// SPDX-License-Identifier: MIT
// Only reads the local fixture in the dedicated staging directory.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

@interface Sink : NSObject <WKScriptMessageHandler, WKNavigationDelegate>
@property BOOL finished;
@property BOOL success;
@end

@implementation Sink
- (void)webView:(WKWebView *)view didFailProvisionalNavigation:(WKNavigation *)n withError:(NSError *)err {
    NSLog(@"navigation failed %ld",(long)err.code);
}
- (void)userContentController:(WKUserContentController *)controller
      didReceiveScriptMessage:(WKScriptMessage *)message {
    if (!message.frameInfo.isMainFrame || ![message.body isKindOfClass:NSDictionary.class]) return;
    NSData *data = [NSJSONSerialization dataWithJSONObject:message.body options:0 error:nil];
    if (!data || data.length > 8192) return;
    fwrite(data.bytes, 1, data.length, stdout);
    putchar('\n');
    fflush(stdout);
    if ([message.body[@"final"] boolValue]) {
        self.finished = YES;
        self.success = [message.body[@"ok"] boolValue];
    }
}
- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)action
    decisionHandler:(void (^)(WKNavigationActionPolicy))reply {
    reply(action.request.URL.isFileURL ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}
@end

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 4 || (strcmp(argv[2],"web") && strcmp(argv[2],"video"))) return 2;
        int seconds = atoi(argv[3]);
        if (seconds < 3 || seconds > 895) return 2;
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        [NSApp finishLaunching];
        NSRect r = NSMakeRect(0, 0, 1440, 810);
        NSWindow *window = [[NSWindow alloc] initWithContentRect:r
            styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
            backing:NSBackingStoreBuffered defer:NO];
        window.releasedWhenClosed = NO;
        window.title = !strcmp(argv[2],"web") ? @"EyeLinux   /   Reading test" : @"EyeLinux   /   Silent 4K playback";
        WKWebViewConfiguration *config = [WKWebViewConfiguration new];
        config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
        config.mediaTypesRequiringUserActionForPlayback = WKAudiovisualMediaTypeNone;
        Sink *sink = [Sink new];
        [config.userContentController addScriptMessageHandler:sink name:@"bench"];
        WKWebView *view = [[WKWebView alloc] initWithFrame:r configuration:config];
        view.navigationDelegate = sink;
        window.contentView = view;
        [window center];
        window.collectionBehavior = NSWindowCollectionBehaviorMoveToActiveSpace | NSWindowCollectionBehaviorFullScreenAuxiliary;
        [window makeKeyAndOrderFront:nil];
        [NSApp activateIgnoringOtherApps:YES];
        NSURL *file = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]]];
        NSURLComponents *c = [NSURLComponents componentsWithURL:file resolvingAgainstBaseURL:NO];
        c.fragment = [NSString stringWithFormat:@"%s-%d", argv[2], seconds];
        [view loadFileURL:c.URL allowingReadAccessToURL:file.URLByDeletingLastPathComponent];
        NSDate *end = [NSDate dateWithTimeIntervalSinceNow:seconds+4];
        while (!sink.finished && window.visible && end.timeIntervalSinceNow > 0) @autoreleasepool {
            NSEvent *event = [NSApp nextEventMatchingMask:NSEventMaskAny
                untilDate:[NSDate dateWithTimeIntervalSinceNow:0.2]
                inMode:NSDefaultRunLoopMode dequeue:YES];
            if (event) [NSApp sendEvent:event];
            [NSApp updateWindows];
        }
        [view stopLoading];
        [window orderOut:nil];
        [config.userContentController removeScriptMessageHandlerForName:@"bench"];
        return sink.success ? 0 : 1;
    }
}
