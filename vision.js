ObjC.import('Foundation');
ObjC.import('Vision');
function run() {
    const data=$.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
    const handler=$.VNImageRequestHandler.alloc.initWithDataOptions(data,$.NSDictionary.dictionary);
    const req=$.VNRecognizeTextRequest.alloc.init;
    req.recognitionLevel=0;
    req.recognitionLanguages=$(['zh-Hans','en-US']);
    req.usesLanguageCorrection=true;
    const error=Ref();
    if(!handler.performRequestsError($([req]),error))return '';
    const result=req.results, lines=[];
    for(let i=0;i<result.count;i++) {
        const candidates=result.objectAtIndex(i).topCandidates(1);
        if(candidates.count)lines.push(ObjC.unwrap(candidates.firstObject.string));
    }
    return lines.join('\n');
}
