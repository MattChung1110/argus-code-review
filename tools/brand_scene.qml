import QtQuick
import QtQuick3D
import QtQuick3D.Helpers
import QtQuick.Shapes

// 標誌的 3D 場景:tools/make_brand.py 用它算出啟動畫面的每一格與圖示。這個檔案不會被軟體本身載入。
//
// 主體是一顆多面體的晶體(八面體):它和軟體網狀圖裡的節點是同一個形狀。
//   晶體的面是半透明的深色玻璃,稜線是發光的細線,裡面有一顆發光的核心,看得到透出來。
//   四周有幾顆小水晶,沒有線連著,各自在它周圍遊走:忽快忽慢、忽遠忽近,不走固定的圓。
// 背景是很深的藍灰色,晶體後面一團柔和的光;沒有地平線、沒有星空。
// t 從 0 到 1 是動畫的一圈,頭尾接得起來。mode 是 "splash"(主體在左邊三分之一)或 "icon"(主體在正中間)。
Item {
    id: stage
    width: 880
    height: 495

    property real t: 0
    property string mode: "splash"
    readonly property bool icon: mode === "icon"
    readonly property real turn: t * 360

    // 八面體:6 個頂點、8 個面。每個面各自的法向量(平面著色,稜角才清楚)
    readonly property var octa: {
        var v = [Qt.vector3d(0, 1.25, 0), Qt.vector3d(0, -1.25, 0), Qt.vector3d(1, 0, 0), Qt.vector3d(-1, 0, 0), Qt.vector3d(0, 0, 1), Qt.vector3d(0, 0, -1)]
        var faces = [[0, 4, 2], [0, 2, 5], [0, 5, 3], [0, 3, 4], [1, 2, 4], [1, 5, 2], [1, 3, 5], [1, 4, 3]]
        var positions = [], normals = [], indexes = [], edges = []
        for (var f = 0; f < faces.length; f++) {
            var a = v[faces[f][0]], b = v[faces[f][1]], c = v[faces[f][2]]
            var n = b.minus(a).crossProduct(c.minus(a)).normalized()
            for (var k = 0; k < 3; k++) {
                positions.push(v[faces[f][k]])
                normals.push(n)
                indexes.push(f * 3 + k)
            }
        }
        var pairs = [[0, 2], [0, 3], [0, 4], [0, 5], [1, 2], [1, 3], [1, 4], [1, 5], [2, 4], [4, 3], [3, 5], [5, 2]]
        for (var e = 0; e < pairs.length; e++) {
            edges.push(v[pairs[e][0]])
            edges.push(v[pairs[e][1]])
        }
        return { "positions": positions, "normals": normals, "indexes": indexes, "edges": edges }
    }
    // 周圍的小水晶。r:軌道半徑(中間那顆的單位);s:大小;tilt、roll:軌道往哪裡傾斜;phase:起點;
    // laps:動畫一圈裡繞幾圈(負的是反方向);spin:自己轉幾圈;pulse、bob:半徑與高度起伏幾次。
    // 這幾個次數都是整數,所以動畫的頭尾接得起來。hot:有問題的那一顆(橘色)。
    readonly property var satellites: [
        { "r": 2.25, "s": 0.20, "tilt": 18, "roll": 8, "phase": 20, "laps": 1, "spin": 2, "pulse": 2, "bob": 1, "hot": false },
        { "r": 2.05, "s": 0.16, "tilt": -34, "roll": -12, "phase": 150, "laps": -1, "spin": 3, "pulse": 1, "bob": 2, "hot": false },
        { "r": 2.55, "s": 0.15, "tilt": 52, "roll": 20, "phase": 250, "laps": 2, "spin": -2, "pulse": 3, "bob": 1, "hot": true },
        { "r": 1.85, "s": 0.13, "tilt": -62, "roll": 5, "phase": 310, "laps": -2, "spin": 2, "pulse": 2, "bob": 3, "hot": false },
        { "r": 2.85, "s": 0.11, "tilt": 8, "roll": -28, "phase": 95, "laps": 1, "spin": -3, "pulse": 1, "bob": 2, "hot": false },
        { "r": 3.10, "s": 0.09, "tilt": -20, "roll": 34, "phase": 200, "laps": -1, "spin": 4, "pulse": 2, "bob": 1, "hot": false }
    ]
    readonly property real unit: 150

    // 背景:很深的藍灰,主體後面一團柔和的光(2D 畫在 3D 後面)
    Rectangle { anchors.fill: parent; color: "#070B16" }
    Shape {
        id: backGlow
        readonly property real cx: stage.icon ? stage.width * 0.5 : stage.width * 0.285
        readonly property real cy: stage.height * 0.5
        readonly property real r: stage.icon ? stage.width * 0.62 : stage.height * 0.95
        anchors.fill: parent
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: backGlow.cx; centerY: backGlow.cy; focalX: backGlow.cx; focalY: backGlow.cy
                centerRadius: backGlow.r
                GradientStop { position: 0.0; color: "#2B4F96" }
                GradientStop { position: 0.35; color: "#16264A" }
                GradientStop { position: 1.0; color: "#070B16" }
            }
            PathRectangle { width: stage.width; height: stage.height }
        }
    }
    Shape {
        id: floorGlow       // 下方一道很淡的冷光,像主體投在地上的反光
        anchors.fill: parent
        readonly property real cx: backGlow.cx
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: floorGlow.cx; centerY: stage.height * 1.05; focalX: floorGlow.cx; focalY: stage.height * 1.05
                centerRadius: stage.height * 0.6
                GradientStop { position: 0.0; color: "#3324A8E0" }
                GradientStop { position: 1.0; color: "#0024A8E0" }
            }
            PathRectangle { width: stage.width; height: stage.height }
        }
    }

    View3D {
        anchors.fill: parent
        camera: camera

        environment: ExtendedSceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.SSAA
            antialiasingQuality: SceneEnvironment.VeryHigh
            tonemapMode: SceneEnvironment.TonemapModeAces
            exposure: 1.5
            lightProbe: Texture {
                textureData: ProceduralSkyTextureData {
                    skyTopColor: "#1A2A4A"
                    skyHorizonColor: "#5B7FC0"
                    groundHorizonColor: "#2A3A60"
                    groundBottomColor: "#0A0F1C"
                    sunEnergy: 0
                    skyEnergy: 1.4
                    groundEnergy: 0.8
                }
            }
            probeExposure: 1.1
            glowEnabled: true
            glowStrength: 1.0
            glowIntensity: 0.7
            glowBloom: 0.4
            glowHDRMinimumValue: 0.9
            glowUseBicubicUpscale: true
            glowLevel: ExtendedSceneEnvironment.GlowLevel.One | ExtendedSceneEnvironment.GlowLevel.Two
                       | ExtendedSceneEnvironment.GlowLevel.Three | ExtendedSceneEnvironment.GlowLevel.Four
            depthOfFieldEnabled: !stage.icon
            depthOfFieldFocusDistance: 1950
            depthOfFieldFocusRange: 700
            depthOfFieldBlurAmount: 6
        }

        Node {
            position: stage.icon ? Qt.vector3d(0, 0, 0) : Qt.vector3d(430, 20, 0)
            eulerRotation: Qt.vector3d(-8, 0, 0)
            PerspectiveCamera {
                id: camera
                z: stage.icon ? 1550 : 1950
                fieldOfView: 30
                clipNear: 20
                clipFar: 10000
            }
        }

        DirectionalLight { eulerRotation: Qt.vector3d(-35, 40, 0); brightness: 2.4; color: "#FFF3E6" }
        DirectionalLight { eulerRotation: Qt.vector3d(20, -150, 0); brightness: 1.4; color: "#5FD8FF" }
        PointLight { position: Qt.vector3d(0, 0, 0); brightness: 6; color: "#7FE6FF"; constantFade: 1; linearFade: 0.004; quadraticFade: 0 }

        Node {
            id: subject
            scale: Qt.vector3d(stage.unit, stage.unit, stage.unit)
            eulerRotation: Qt.vector3d(14 + 6 * Math.sin(stage.t * 2 * Math.PI), stage.turn, 0)

            // 核心:晶體裡面一顆發光的球
            Model {
                source: "#Sphere"
                scale: Qt.vector3d(0.0026, 0.0026, 0.0026)
                materials: PrincipledMaterial {
                    baseColor: "#000000"
                    emissiveFactor: Qt.vector3d(1.4 + 0.3 * Math.sin(stage.t * 4 * Math.PI), 3.2 + 0.5 * Math.sin(stage.t * 4 * Math.PI), 4.2)
                }
            }
            // 晶體的面:深色、半透明、拋光
            Model {
                geometry: ProceduralMesh { positions: stage.octa.positions; normals: stage.octa.normals; indexes: stage.octa.indexes }
                materials: PrincipledMaterial {
                    baseColor: "#1E3F86"
                    metalness: 0.55
                    roughness: 0.1
                    specularAmount: 1
                    clearcoatAmount: 1
                    clearcoatRoughnessAmount: 0.05
                    opacity: 0.72
                    alphaMode: PrincipledMaterial.Blend
                    cullMode: Material.NoCulling
                    emissiveFactor: Qt.vector3d(0.02, 0.06, 0.12)
                }
            }
            // 稜線:發光的細管子(線條只有一個像素,看起來太單薄)
            Repeater3D {
                model: stage.octa.edges.length / 2
                delegate: Node {
                    required property int index
                    readonly property vector3d a: stage.octa.edges[index * 2]
                    readonly property vector3d b: stage.octa.edges[index * 2 + 1]
                    position: a.plus(b).times(0.5)
                    rotation: Quaternion.lookAt(a, b)
                    Model {
                        source: "#Cylinder"
                        eulerRotation.x: 90
                        scale: Qt.vector3d(0.00028, a.minus(b).length() / 100, 0.00028)
                        materials: PrincipledMaterial {
                            baseColor: "#000000"
                            emissiveFactor: Qt.vector3d(0.28, 0.85, 1.25)
                        }
                    }
                }
            }
        }
        // 周圍的小水晶:沒有線連到中間,各自在自己的軌道上繞,自己也在轉,還會上下浮動。
        // 它們不跟著中間那顆一起轉(不在 subject 底下),所以每一顆的速度、方向、傾斜都不一樣。
        Repeater3D {
            model: stage.satellites
            delegate: Node {
                id: orbit
                required property var modelData
                required property int index
                // 遊走:不是在一個圓上等速繞。前進的角度忽快忽慢(有時還會倒退一小段),離中間的距離忽遠忽近,
                // 高度上下飄,軌道的傾斜也一直在變。每一項都是幾個不同快慢的起伏疊起來,每一顆的相位不同,
                // 所以看不出規律;起伏的次數都是整數,動畫的頭尾仍然接得起來。
                readonly property real turns: stage.t * 2 * Math.PI
                readonly property real seed: index * 2.399 + modelData.phase / 57.3
                readonly property real angle: stage.t * 360 * modelData.laps + modelData.phase
                                              + 48 * Math.sin(turns * 2 + seed) + 27 * Math.sin(turns * 3 + seed * 1.7)
                                              + 14 * Math.sin(turns * 5 + seed * 0.6)
                eulerRotation: Qt.vector3d(modelData.tilt + 22 * Math.sin(turns * (1 + index % 3) + seed * 1.3),
                                           angle, modelData.roll + 18 * Math.sin(turns * 2 + seed * 2.1))
                Node {
                    position: Qt.vector3d(stage.unit * (modelData.r + 0.38 * Math.sin(turns * modelData.pulse + seed)
                                                        + 0.24 * Math.sin(turns * (modelData.pulse + 2) + seed * 1.9)
                                                        + 0.13 * Math.sin(turns * 7 + seed * 0.8)),
                                          stage.unit * (0.42 * Math.sin(turns * modelData.bob + seed * 1.4)
                                                        + 0.26 * Math.sin(turns * (modelData.bob + 3) + seed * 0.5)), 0)
                    scale: Qt.vector3d(stage.unit * modelData.s, stage.unit * modelData.s, stage.unit * modelData.s)
                    eulerRotation: Qt.vector3d(20 + modelData.tilt * 0.3, -orbit.angle + stage.t * 360 * modelData.spin, 12)
                    Model {
                        geometry: ProceduralMesh { positions: stage.octa.positions; normals: stage.octa.normals; indexes: stage.octa.indexes }
                        materials: PrincipledMaterial {
                            baseColor: modelData.hot ? "#8A4A12" : "#2A56B0"
                            metalness: 0.5
                            roughness: 0.12
                            specularAmount: 1
                            clearcoatAmount: 1
                            clearcoatRoughnessAmount: 0.05
                            opacity: 0.82
                            alphaMode: PrincipledMaterial.Blend
                            cullMode: Material.NoCulling
                            emissiveFactor: modelData.hot ? Qt.vector3d(1.5, 0.6, 0.12) : Qt.vector3d(0.10, 0.34, 0.62)
                        }
                    }
                    Model {
                        geometry: ProceduralMesh { primitiveMode: ProceduralMesh.Lines; positions: stage.octa.edges }
                        materials: PrincipledMaterial {
                            baseColor: "#000000"
                            emissiveFactor: modelData.hot ? Qt.vector3d(2.8, 1.3, 0.3) : Qt.vector3d(0.5, 1.4, 2.0)
                        }
                    }
                }
            }
        }
    }
}
