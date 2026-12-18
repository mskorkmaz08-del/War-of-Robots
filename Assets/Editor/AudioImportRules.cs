using UnityEditor;
using UnityEngine;

namespace RobotArena.EditorTools
{
    /// <summary>
    /// Import settings for Resources/Audio (Unity 6 API: preloadAudioData lives on the sample
    /// settings since 2022.2). Music and ambience beds stay compressed in memory: about 1 MB a
    /// minute instead of ~21 MB decoded, they load off the main thread, and on iPhone they
    /// still play with the ringer switch on silent (decompressed clips may not). Sound effects
    /// are short, mono and decompressed on load for the lowest start latency; the browser
    /// decodes them to float32 anyway, so mono halves their memory.
    /// </summary>
    public class AudioImportRules : AssetPostprocessor
    {
        void OnPreprocessAudio()
        {
            string p = assetPath.Replace('\\', '/');
            if (!p.StartsWith("Assets/Resources/Audio/")) return;
            var ai = (AudioImporter)assetImporter;
            string name = System.IO.Path.GetFileNameWithoutExtension(p);
            var s = ai.defaultSampleSettings;
            if (name.StartsWith("music_") || name.StartsWith("amb_") || name.StartsWith("ambience_"))
            {
                s.loadType = AudioClipLoadType.CompressedInMemory;
                s.compressionFormat = AudioCompressionFormat.Vorbis;
                s.quality = 0.5f;
                s.preloadAudioData = true;
                ai.loadInBackground = true;
                ai.forceToMono = false;
            }
            else
            {
                s.loadType = AudioClipLoadType.DecompressOnLoad;
                s.compressionFormat = AudioCompressionFormat.Vorbis;
                s.quality = 0.7f;
                s.preloadAudioData = true;
                ai.loadInBackground = false;
                ai.forceToMono = true;
            }
            s.sampleRateSetting = AudioSampleRateSetting.PreserveSampleRate;
            ai.defaultSampleSettings = s;
        }
    }
}
