// 啟動畫面與圖示的背景光:中間最亮、往外慢慢淡掉的一團藍光(加在背景上)
void MAIN()
{
    vec2 p = UV0 * 2.0 - 1.0;
    float d = length(p);
    float glow = exp(-d * d * 9.0);
    FRAGCOLOR = vec4(vec3(0.16, 0.36, 0.75) * glow * 0.9, glow);
}
