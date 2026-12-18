using UnityEditor;
using UnityEditor.Build;
using UnityEngine;

namespace RobotArena.EditorTools
{
    /// <summary>
    /// Import settings for the PBR textures and the sky photo: masks and normal maps are
    /// data (linear, not sRGB), surface textures tile, and everything stays phone-sized.
    /// </summary>
    public class TextureImportRules : AssetPostprocessor
    {
        /// <summary>Raise when the rules change: Unity then re-imports the textures (also in a cached CI Library).</summary>
        public override uint GetVersion() => 2;

        /// <summary>Unity's own name for the Web platform in texture import overrides ("WebGL").</summary>
        static string WebPlatform => NamedBuildTarget.WebGL.TargetName;

        void OnPreprocessTexture()
        {
            string p = assetPath.Replace('\\', '/');
            var ti = (TextureImporter)assetImporter;
            ApplyRules(p, ti);
            WebFormat(p, ti);
        }

        /// <summary>
        /// Web build: ASTC block size per kind of texture (iPhone and Android GPUs read ASTC
        /// natively; the build's default format is ASTC too, see CIBuild). Bits per pixel:
        /// 6x6 = 3.6 (close to DXT1's 4), 5x5 = 5.1, 4x4 = 8 (like DXT5). Normal maps (DXT1
        /// before) and the smoke/fire sheets get 5x5; cut-out alpha edges, UI and the sky
        /// gradient 4x4 (DXT5-level). The download stays about the same size as with DXT.
        /// </summary>
        static void WebFormat(string p, TextureImporter ti)
        {
            TextureImporterFormat f;
            if (p.StartsWith("Assets/Textures/Pbr/")) f = p.EndsWith("_n.jpg") ? TextureImporterFormat.ASTC_5x5 : TextureImporterFormat.ASTC_6x6;
            else if (p.StartsWith("Assets/Resources/Fx/")) f = TextureImporterFormat.ASTC_5x5;
            else if (p.StartsWith("Assets/Textures/Maps/") || p == "Assets/Textures/Sky.jpg") f = TextureImporterFormat.ASTC_4x4;
            else if (p.StartsWith("Assets/Resources/UI/") && !p.Contains("/UI/Icons/")) f = TextureImporterFormat.ASTC_4x4;
            else return; // uncompressed icons and everything else: build default (ASTC) or as imported
            ti.SetPlatformTextureSettings(new TextureImporterPlatformSettings
            {
                name = WebPlatform,
                overridden = true,
                maxTextureSize = ti.maxTextureSize,
                format = f,
                compressionQuality = 50,
                textureCompression = TextureImporterCompression.Compressed
            });
        }

        /// <summary>Build log proof of the format a texture gets on the Web.</summary>
        public static void LogWebGLFormat(string path)
        {
            var ti = AssetImporter.GetAtPath(path) as TextureImporter;
            if (ti == null) { Debug.Log("[TextureImportRules] " + path + " not found"); return; }
            var s = ti.GetPlatformTextureSettings(WebPlatform);
            Debug.Log("[TextureImportRules] " + path + " on " + WebPlatform + ": " + (s.overridden ? s.format.ToString() : "build default") + ", max " + s.maxTextureSize);
        }

        static void ApplyRules(string p, TextureImporter ti)
        {
            if (p.StartsWith("Assets/Textures/Pbr/"))
            {
                bool data = p.EndsWith("_mask.jpg") || p.EndsWith("_n.jpg");
                ti.textureType = TextureImporterType.Default;
                ti.sRGBTexture = !data;
                ti.wrapMode = TextureWrapMode.Repeat;
                ti.mipmapEnabled = true;
                ti.anisoLevel = 4;
                // Terrain roughness/AO masks are soft: half size keeps the download small.
                ti.maxTextureSize = p.Contains("/terrain_") && p.EndsWith("_mask.jpg") ? 512 : 1024;
                ti.textureCompression = TextureImporterCompression.Compressed;
            }
            else if (p.StartsWith("Assets/Resources/Fx/"))
            {
                // Particle puff sheets: keep alpha, no tiling bleed between cells.
                ti.textureType = TextureImporterType.Default;
                ti.sRGBTexture = true;
                ti.alphaSource = TextureImporterAlphaSource.FromInput;
                ti.alphaIsTransparency = true;
                ti.wrapMode = TextureWrapMode.Clamp;
                ti.mipmapEnabled = true;
                ti.maxTextureSize = 1024;
                ti.textureCompression = TextureImporterCompression.Compressed;
            }
            else if (p.StartsWith("Assets/Textures/Maps/"))
            {
                // Leaf atlas and tree cards of the new maps: cut-out alpha that must not thin
                // away in the small mip levels (distant crowns would turn see-through).
                ti.textureType = TextureImporterType.Default;
                ti.sRGBTexture = true;
                ti.alphaSource = TextureImporterAlphaSource.FromInput;
                ti.alphaIsTransparency = true;
                ti.wrapMode = TextureWrapMode.Clamp;
                ti.mipmapEnabled = true;
                ti.mipMapsPreserveCoverage = true;
                ti.alphaTestReferenceValue = 0.5f;
                ti.maxTextureSize = 1024;
                ti.textureCompression = TextureImporterCompression.CompressedHQ;
            }
            else if (p.StartsWith("Assets/Resources/UI/"))
            {
                // UI art such as the game logo: a sprite with clean transparent edges.
                ti.textureType = TextureImporterType.Sprite;
                ti.spriteImportMode = SpriteImportMode.Single;
                ti.sRGBTexture = true;
                ti.alphaIsTransparency = true;
                ti.wrapMode = TextureWrapMode.Clamp;
                ti.mipmapEnabled = true;
                // The full title logo is wide and must stay sharp on big screens.
                ti.maxTextureSize = p.EndsWith("LogoTitle.png") ? 2048 : 512;
                ti.textureCompression = p.Contains("/UI/Icons/") ? TextureImporterCompression.Uncompressed : TextureImporterCompression.CompressedHQ;
            }
            else if (p == "Assets/Art/AppIcon.png")
            {
                // Home-screen icon: Unity scales it to every icon size itself.
                ti.textureType = TextureImporterType.Default;
                ti.sRGBTexture = true;
                ti.mipmapEnabled = false;
                ti.maxTextureSize = 1024;
                ti.npotScale = TextureImporterNPOTScale.None;
                ti.textureCompression = TextureImporterCompression.Uncompressed;
            }
            else if (p == "Assets/Textures/Sky.jpg")
            {
                ti.textureType = TextureImporterType.Default;
                ti.sRGBTexture = true;
                ti.wrapModeU = TextureWrapMode.Repeat;
                ti.wrapModeV = TextureWrapMode.Clamp;
                ti.mipmapEnabled = false;
                ti.maxTextureSize = 2048;
                ti.npotScale = TextureImporterNPOTScale.None;
                ti.textureCompression = TextureImporterCompression.CompressedHQ;
            }
        }
    }
}
