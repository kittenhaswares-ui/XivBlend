namespace Meddle.Plugin.Services;

/// <summary>
/// Browser groups keyed by Emote sheet row ID. Names and slash commands vary
/// by client language. Gestures without a clear mood are grouped by activity.
/// Unknown rows stay discoverable without changing export eligibility.
/// </summary>
internal static class EmoteEmotion
{
    public static string Classify(uint emoteId) => emoteId switch
    {
        18 or 20 or 21 or 48 or 69 or 70 or 81 or 163 or 187 or 236 or 246 or 258 or 259 or 260
            or 261 or 262 or 312 or 328 => "Joy",
        4 or 9 or 35 or 46 or 64 or 105 or 112 or 113 or 146 or 152 or 162 or 274 or 283 => "Affection",
        2 or 3 or 14 or 38 or 40 or 78 or 111 or 141 or 196 or 215 or 233 or 294 or 309 => "Anger",
        10 or 49 or 74 or 77 or 137 or 161 or 204 or 273 => "Sadness & pain",
        26 or 75 or 79 or 80 or 169 or 214 or 256 => "Fear & worry",
        1 or 32 or 76 or 125 or 171 or 291 or 308 => "Surprise",
        12 or 17 or 22 or 33 or 39 or 83 or 183 or 188 or 209 or 230 or 332 => "Curiosity & doubt",
        30 or 71 or 72 or 127 or 139 or 153 or 160 or 190 or 195 or 240 or 257 or 275 or 276 => "Confidence",
        28 or 54 or 84 or 85 or 133 or 143 or 178 or 184 or 194 or 197 or 222 or 228 or 229 or 245
            or 252 or 277 or 284 => "Playfulness",
        13 or 36 or 50 or 52 or 68 or 73 or 82 or 158 or 165 or 170 or 180 or 181 or 203 or 293 => "Calm & fatigue",
        5 or 15 or 16 or 19 or 31 or 41 or 47 or 55 or 56 or 57 or 58 or 59 or 115 or 124 or 140
            or 154 or 172 or 263 or 285 => "Greetings & respect",
        6 or 7 or 29 or 34 or 65 or 66 or 67 or 199 or 202 or 210 or 211 or 213 or 248 or 264 or 265
            or 266 or 310 or 311 or 314 or 315 or 316 or 321 or 322 or 323 or 324 => "Cheers & celebration",
        8 or 23 or 24 or 25 or 27 or 42 or 43 or 106 or 142 or 159 or 182 or 189 or 208 or 231
            or 251 or 279 => "Communication",
        11 or 101 or 102 or 103 or 104 or 109 or 118 or 119 or 120 or 126 or 129 or 145 or 149 or 173
            or 174 or 176 or 185 or 186 or 192 or 193 or 198 or 212 or 216 or 217 or 250 or 269 or 292
            or 297 or 329 => "Dance & music",
        37 or 44 or 45 or 114 or 123 or 128 or 130 or 131 or 132 or 134 or 135 or 136 or 148 or 155
            or 156 or 157 or 164 or 166 or 200 or 201 or 241 or 242 or 282 or 304 or 313 => "Poses & exercise",
        62 or 63 or 144 or 167 or 175 or 205 or 224 or 225 or 226 or 227 or 249 or 267 or 272 => "Magic & effects",
        206 or 220 or 221 or 232 or 234 or 235 or 239 or 247 or 271 or 298 or 299 or 300 or 301 or 302
            or 303 or 305 or 306 or 330 or 331 => "Food & drink",
        191 or 207 or 223 or 270 or 278 or 280 or 281 or 286 or 288 or 295 or 296 or 307 or 317
            or 326 or 327 => "Everyday activities",
        _ => "Other",
    };
}
