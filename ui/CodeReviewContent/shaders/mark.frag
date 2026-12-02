#version 440
// 側欄標誌:從拼好的動畫圖(mark_atlas.png)取出第 frame 格播放,前後兩格之間平滑地混合。
// frame 由 UniformAnimator 在繪圖執行緒上推進,程式主執行緒再忙也照樣轉。
// glow 把顏色往 tint(金色、結果的顏色、白光)染過去。
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float frame;
    float cols;
    float rows;
    float count;
    float glow;
    vec4 tint;
};
layout(binding = 1) uniform sampler2D atlas;

vec4 cell(float index, vec2 uv)
{
    vec2 at = vec2(mod(index, cols), floor(index / cols));
    return texture(atlas, (at + uv) / vec2(cols, rows));
}

void main()
{
    float f = mod(frame, count);
    float i0 = floor(f);
    float i1 = mod(i0 + 1.0, count);
    vec4 c = mix(cell(i0, qt_TexCoord0), cell(i1, qt_TexCoord0), f - i0);
    float lum = dot(c.rgb, vec3(0.30, 0.59, 0.11));
    vec3 stained = min(tint.rgb * (0.35 * c.a + 1.25 * lum), vec3(c.a));     // 保持預乘的透明度
    c.rgb = mix(c.rgb, stained, clamp(glow, 0.0, 1.0) * 0.8);
    fragColor = c * qt_Opacity;
}
