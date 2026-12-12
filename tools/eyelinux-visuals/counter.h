/* SPDX-License-Identifier: MIT */
/* The e is also the eyelid. All distances here are in type units. The
 * counter keeps a fine black border between the eye and the letter. */
static unsigned counter(float x,float y,float light,float opening,float look,float zoom) {
    const float radius=2.19f,pupilY=-.35f;
    float b=y-2.96f;
    if(sq(x/7.06f)+sq(b/7.89f)>1) return 0;
    if(b>-.86f) {
        // Lower bowl and crossbar stay fixed through the blink.
        if(b>.80f && ((sq(x/5.06f)+sq(b/6.01f)<1) ||
            (x>0 && b<3.4f+.05f*x))) return 0;
    } else if(sq(x/5.18f)+sq(b/6.16f)<1) {
        float floor=1.55f;
        float top=2.96f-5.52f*sqrtf(fmaxf(0,1-sq(x/4.59f)));
        if(y>=floor || y<mix(floor,top,opening)) return 0;
        float dx=x-look,dy=y-pupilY;
        // Single, upper-right catchlight in a solid black pupil.
        if(dx*dx+dy*dy<radius*radius && sq(dx-.86f)+sq(dy+.87f)>sq(.68f*ease(zoom,24,11)))
            return 0;
    }
    return pack(mul(white,light));
}
