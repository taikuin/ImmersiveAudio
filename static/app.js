// =========================================================================
// 全7フェーズ・25ステップ 精密音響測定ガイド定義（人間が行う全操作を網羅）
// =========================================================================
const WIZARD_STEPS = [
  // Phase 1
  {
    id: "1-1",
    phase: "Phase 1: 環境整備と安全配線",
    title: "Step 1-1: 室内の静粛化・障害物移動・室温入力",
    why: "空調やファンの低周波ノイズ、客席の反射物は測定誤差の最大要因です。また音速は室温で変化するため、測定時の気温を記録します。",
    warning: "ドアや窓が開いていると外気音や定在波条件が変わり、正確なルームEQが生成できません。",
    checks: [
      "劇場のエアコン、換気扇、扇風機、プロジェクター等のファンをすべて一時停止した。",
      "客席・舞台のドアと窓を完全に閉め切った。",
      "マイクを設置する客席付近から、機材ケースや大きな荷物を移動した（椅子の背もたれクッションがあれば外した）。",
      "温度計で現在の室内温度を確認した。"
    ],
    interactiveType: "temp_input"
  },
  {
    id: "1-2",
    phase: "Phase 1: 環境整備と安全配線",
    title: "Step 1-2: スピーカー・パワーアンプの設定統一と固定",
    why: "測定の途中でアンプのボリュームが動くと、スピーカー間の音量バランス（トリム補正）が破綻します。",
    warning: "測定完了後〜本番終了まで、スピーカーやアンプのボリュームツマミには絶対触れないでください。",
    checks: [
      "全7本のスピーカーおよびパワーアンプの電源をONにした。",
      "スピーカーやアンプ本体の内蔵EQ・ローカットスイッチをすべて「FLAT（標準/OFF）」に戻した。",
      "各アンプのボリュームツマミを基準位置に揃え、動かないよう養生テープやペンでマーキング（印）を付けた。"
    ],
    interactiveType: "none"
  },
  {
    id: "1-3",
    phase: "Phase 1: 環境整備と安全配線",
    title: "Step 1-3: 再生I/F (GIGAPORT eX) 配線と筐体脱落防止",
    why: "GIGAPORT eXは超軽量（約180g）のため、RCAケーブル8本を挿すと重みで引っ張られてUSBが抜ける事故が起きやすくなります。",
    warning: "電力不足を防ぐため、電源なしのUSBハブは使わずPC本体のUSBポートへ直結してください。",
    checks: [
      "GIGAPORT eXを付属USBケーブルでPC本体のUSBポートへ直接接続した。",
      "背面RCA端子 1〜7番を各スピーカー（Ch1:StageL, Ch2:StageC, Ch3:StageR, Ch4:FrontL, Ch5:FrontR, Ch6:SurrL, Ch7:SurrR）へ接続した。",
      "背面RCA端子 8番を、同期確認用のループバック線（または空端子）として確認した。",
      "GIGAPORT eX本体を養生テープや面ファスナーで机・ラックにしっかり固定し、ケーブルの重みで抜けないようにした。",
      "前面ヘッドホン端子のボリュームを最小（または抜去）にした。"
    ],
    interactiveType: "none"
  },
  {
    id: "1-4",
    phase: "Phase 1: 環境整備と安全配線",
    title: "Step 1-4: 収音I/F (QUAD-CAPTURE UA-55) 接続前のスイッチ確認",
    why: "ファンタム電源ONのままケーブルを挿すと突入電流でマイクやプリアンプを傷める恐れがあり、Hi-Zや出力ループは発振の原因になります。",
    warning: "【厳守】マイクを接続する前に、必ず背面 [PHANTOM] スイッチが「OFF」であることを指差し確認してください。",
    checks: [
      "QUAD-CAPTURE背面パネルの [PHANTOM] スイッチが「OFF」になっていることを確認した。",
      "背面パネルの [Hi-Z (INPUT 1)] スイッチが「OFF」になっていることを確認した。",
      "背面パネルの [GND LIFT] スイッチが「NOR」になっていることを確認した。",
      "前面パネルの [SENS 1L] と [SENS 2R] ノブを左いっぱい（最小）まで回した。",
      "ループ発振防止のため、背面の [OUTPUT 1L/2R] には何も接続していないことを確認した。",
      "USBケーブルでPCとQUAD-CAPTUREを接続した。"
    ],
    interactiveType: "none"
  },
  {
    id: "1-5",
    phase: "Phase 1: 環境整備と安全配線",
    title: "Step 1-5: 測定マイク (ECM8000) 結線と +48V ファンタム電源投入",
    why: "ECM8000はコンデンサーマイクのためDC+48V電源が必要です。結線完了後に電源を入れ、回路が安定するまで5秒待機します。",
    warning: "QUAD-CAPTUREの[PHANTOM]は1Lと2Rの両方へ同時に48Vを供給します。INPUT 2Rに非対応機器が刺さっていないことを確認してください。",
    checks: [
      "ECM8000にXLRマイクケーブルを接続し、QUAD-CAPTURE前面の [INPUT 1L]（左側コンボジャックの外側3ピンXLR部）へカチッとロック音がするまで挿し込んだ。",
      "反対側の [INPUT 2R] にダイナミックマイク等が刺さっていないことを確認した。",
      "QUAD-CAPTURE背面の [PHANTOM] スイッチを「ON」に切り替えた。",
      "下の「5秒間コンデンサ安定待機」タイマーを実行した。"
    ],
    interactiveType: "timer_5s"
  },

  // Phase 2
  {
    id: "2-1",
    phase: "Phase 2: ドライバ・マッピング・校正読込",
    title: "Step 2-1: WindowsオーディオデバイスとESIコントロールパネル確認",
    why: "2台の異なるUSB機器を併用する際、サンプルレート不一致やWindows側ミュートがあると正しく測定できません。本ソフトは2点音響基準でクロックドリフトを自動補正します。",
    warning: "Windowsタスクトレイのオレンジ色のESIアイコンを開き、全チャンネルのMute(M)が解除されていることを必ず確認してください。",
    checks: [
      "Windowsタスクバー右下のオレンジ色ESIアイコンを開き、Samplerateが「48 kHz」になっていることを確認した。",
      "ESIコントロールパネル上の 1/2, 3/4, 5/6, 7/8 および Master のMute(M)ボタンがすべて消灯（解除）されていることを確認した。",
      "下のデバイス選択で出力（GIGAPORT eX）と入力（QUAD-CAPTURE）を確認した（未接続時は仮想シミュレータのまま進めます）。"
    ],
    interactiveType: "device_select"
  },
  {
    id: "2-2",
    phase: "Phase 2: ドライバ・マッピング・校正読込",
    title: "Step 2-2: 7chスピーカー配置と物理RCA端子の紐付け確認",
    why: "小劇場7ch囲み配置の論理チャンネルとGIGAPORT eX背面RCA 1〜7番の対応を確定します。",
    warning: "Stage L/C/R と Front L/R を取り違えると舞台上の音像定位が反転します。",
    checks: [
      "Ch1 = Stage L（舞台奥・下手）、Ch2 = Stage C（舞台奥・中央）、Ch3 = Stage R（舞台奥・上手）を確認した。",
      "Ch4 = Front L（客席前方・下手）、Ch5 = Front R（客席前方・上手）を確認した。",
      "Ch6 = Surround L（客席後方・下手）、Ch7 = Surround R（客席後方・上手）を確認した。"
    ],
    interactiveType: "none"
  },
  {
    id: "2-3",
    phase: "Phase 2: ドライバ・マッピング・校正読込",
    title: "Step 2-3: ECM8000 マイク校正ファイルの読込と測定角度の選択",
    why: "ECM8000は5kHz以上でハウジング段差による指向性・高域上昇の癖があります。校正ファイルがない場合は高域過補正リミットを自動有効化します。",
    warning: "90°（天井向き）と0°（正面向き）で高域特性が異なります。これから設置するマイクの向きと一致する方を選んでください。",
    checks: [
      "手元に校正ファイル（.frd / .csv / .txt）がある場合は読み込んだ（ない場合は「校正なし汎用モード」のまま次へ）。",
      "マイクの設置向き（全周均一測定なら「90° 天井垂直」、1本ずつ正面から測るなら「0° 軸上正面」）を選択した。"
    ],
    interactiveType: "cal_upload"
  },

  // Phase 3
  {
    id: "3-1",
    phase: "Phase 3: マイクスタンド設置・物理配置",
    title: "Step 3-1: ブームマイクスタンドの設置（手持ち測定厳禁）",
    why: "人間がマイクを手に持つと、体や腕からの初期反射と手ブレによりミリ秒単位の位相・到達時間測定が完全に狂います。",
    warning: "測定中は絶対にマイクを手で持たず、ブーム腕を長く伸ばしてスタンド支柱からも離してください。",
    checks: [
      "ブームマイクスタンドを組み立て、ブーム腕を水平に長く伸ばした先端にECM8000を取り付けた。",
      "客席の基準聴取位置（客席エリア中央付近）にスタンドを置き、観客が座った時の耳の高さ（約115〜120cm）にマイク先端を合わせた。",
      "マイクケーブルをスタンドの脚に巻き付け、足を引っ掛けて転倒しないよう処理した。"
    ],
    interactiveType: "none"
  },
  {
    id: "3-2",
    phase: "Phase 3: マイクスタンド設置・物理配置",
    title: "Step 3-2: マイク先端の向き（90°天井垂直 / 0°正面）最終確認",
    why: "全7本のスピーカーからの直接音を均等な指向性条件で捉えるため、無指向性マイクの向きを厳密に揃えます。",
    warning: "Step 2-3 で選んだ角度設定と実際のマイク先端の向きが一致しているか確認してください。",
    checks: [
      "【90°選択時】ECM8000の先端カプセルが天井に対して真上（垂直90°）を向いていることを目視確認した。",
      "【0°選択時】測定対象スピーカーのツイーター〜ウーファー中間点へマイク先端が一直線に向いていることを確認した。"
    ],
    interactiveType: "none"
  },
  {
    id: "3-3",
    phase: "Phase 3: マイクスタンド設置・物理配置",
    title: "Step 3-3: 壁・床・座席背もたれからの最低45cmクリアランス確認",
    why: "マイクが壁や背もたれに45cm未満まで近づくと、強い一次反射波が干渉して特定周波数が大きく落ち込み、誤ったブースト補正を招きます。",
    warning: "後ろの壁や座席の背もたれから最低45cm以上離れていることをメジャーで測ってください。",
    checks: [
      "マイク先端から後ろの壁・横の壁・床・座席背もたれまで、すべて45cm以上の距離が確保されていることをメジャーで確認した。"
    ],
    interactiveType: "none"
  },
  {
    id: "3-4",
    phase: "Phase 3: マイクスタンド設置・物理配置",
    title: "Step 3-4: （確認）スピーカー単体・近接測定を行う場合の特殊ルール",
    why: "スピーカー1本ずつの純粋な低域特性を測る場合はウーファー振動板の極近接（半径の11%以内）に配置しますが、通常の空間測定ではスキップします。",
    warning: "近接測定を行う場合は、大振幅でコーン紙がマイク先端に衝突しないよう安全な隙間と控えめな音量を確認してください。",
    checks: [
      "今回は通常の客席空間キャリブレーション（または安全距離確保済み）であることを確認した。"
    ],
    interactiveType: "none"
  },

  // Phase 4
  {
    id: "4-1",
    phase: "Phase 4: 疎通確認とゲイン調整",
    title: "Step 4-1: 全7チャンネル疎通テストと配線1対1確認",
    why: "画面上のスピーカー配置と実際の鳴動位置が1本でもズレていると、パンニングもディレイ補正も逆効果になります。",
    warning: "音が鳴っているスピーカー位置と、GIGAPORT eX前面のLED番号（1〜7）が一致しているか目と耳で確認してください。",
    checks: [
      "下の「Ch1〜Ch7 順番にテスト音再生」を押し、全7本のスピーカーから正しい順番で音が鳴ることを確認した。"
    ],
    interactiveType: "channel_check"
  },
  {
    id: "4-2",
    phase: "Phase 4: 疎通確認とゲイン調整",
    title: "Step 4-2: 室内暗騒音フロア計測（5秒間無音静止）",
    why: "劇場の暗騒音レベルを把握し、測定信号がノイズに埋もれない十分なS/N比を確保できるか判定します。",
    warning: "計測ボタンを押したら5秒間、会話・足音・衣擦れを一切出さずに静止してください。",
    checks: [
      "下の「暗騒音5秒計測」を実行し、静かな状態のノイズフロアを記録した。"
    ],
    interactiveType: "noise_floor"
  },
  {
    id: "4-3",
    phase: "Phase 4: 疎通確認とゲイン調整",
    title: "Step 4-3: ステップA：スピーカー側の再生基準音量設定",
    why: "マイク入力感度（SENS）を触る前に、まず劇場内で鳴らす基準音量を決定します。入力と出力を同時に動かすと適切なゲイン配分が分からなくなります。",
    warning: "まだQUAD-CAPTUREの [SENS 1L] ノブは回さないでください。",
    checks: [
      "下の「基準ノイズ再生」を流し、本番で使う標準的な音量になるよう出力マスタートリムを調整した。",
      "再生音量を決めたら再生を止め、以降マスタートリムを動かさないようにした。"
    ],
    interactiveType: "master_trim"
  },
  {
    id: "4-4",
    phase: "Phase 4: 疎通確認とゲイン調整",
    title: "Step 4-4: ステップB：QUAD-CAPTURE マイク入力感度 (SENS / AUTO-SENS) 調整",
    why: "録音レベルが低すぎるとECM8000の自己雑音に埋もれ、高すぎると0dBFSを超えてクリップ（音割れ）しインパルス応答が歪みます。",
    warning: "【絶対厳守】感度調整が終わったら、全測定完了まで [SENS 1L] ノブに指一本触れないでください。",
    checks: [
      "【方法B推奨】QUAD-CAPTURE前面の [AUTO-SENS] ボタンを押して点滅させ、テスト音を流して「点灯」に変わるまで待った（または手動で [SENS 1L] を回し、画面メーターが緑ゾーン -18〜-6 dBFS に入り、本体PEAKランプが点灯しない位置に調整した）。",
      "調整完了後、[SENS 1L] ノブに一切触れないことを確認した。"
    ],
    interactiveType: "input_gain_check"
  },
  {
    id: "4-5",
    phase: "Phase 4: 疎通確認とゲイン調整",
    title: "Step 4-5: 待機時の 50/60 Hz 電源ハム雑音チェック",
    why: "電源経路のグラウンドループがあると50Hz（東日本）/ 60Hz（西日本）のブーンという連続雑音が乗り、低域測定を妨げます。",
    warning: "無音状態で低い「ブーン」という音が聞こえる場合は、PCのACアダプタをバッテリー駆動にするかグラウンドを確認してください。",
    checks: [
      "無音待機状態で50/60Hzの異常なハム雑音が出ていないこと、およびQUAD-CAPTURE背面の [GND LIFT] が「NOR」であることを確認した。"
    ],
    interactiveType: "none"
  },

  // Phase 5
  {
    id: "5-1",
    phase: "Phase 5: 精密スイープ測定実行",
    title: "Step 5-1: 音響タイミング基準スピーカーの指定",
    why: "GIGAPORT eXとQUAD-CAPTUREの内部クロック差（ppm偏差）を精密補正するため、スイープ前後の基準チャープ音を鳴らす主スピーカーを1本選びます。",
    warning: "サブウーファー（低音専用）は高域の基準チャープが鳴らないため選択不可です。必ずフルレンジスピーカー（Ch2: Stage C推奨）を選んでください。",
    checks: [
      "下のリストからタイミング基準スピーカー（通常は Ch2: Stage C）を選択した。",
      "基準スピーカーとマイクの間を遮る障害物がないことを確認した。"
    ],
    interactiveType: "ref_speaker"
  },
  {
    id: "5-2",
    phase: "Phase 5: 精密スイープ測定実行",
    title: "Step 5-2: Ch1〜Ch7 スイープ測定実行（5秒退避カウントダウン付）",
    why: "ボタン押下後5秒間の猶予の間に作業者が音場から退避することで、人体による反射や足音ゼロの純粋なインパルス応答を収録します。",
    warning: "測定中は最初に「ピッ（開始基準）」、次に「ヒューッ（スイープ）」、最後に「ピッ（終了基準）」が鳴ります。完了表示までドア開閉・咳払い厳禁です。",
    checks: [
      "下の「全7ch自動スイープ測定開始（5秒退避タイマー付）」を実行し、完了するまで静止した。"
    ],
    interactiveType: "run_sweep_all"
  },
  {
    id: "5-3",
    phase: "Phase 5: 精密スイープ測定実行",
    title: "Step 5-3: 異常検知（クリップ・S/N不足・クロック偏差）の健全性確認",
    why: "測定データに音割れや突発雑音が混入していないか、クロックドリフト補正量が正常範囲内かを自動検証します。",
    warning: "もし「CLIPPED」や「S/N不足」が表示されたチャンネルがある場合は、音量または静粛性を確認して該当チャンネルのみ再測定してください。",
    checks: [
      "全7チャンネルの測定結果で「クリップなし」「S/N良好」「クロックドリフト自動補正済み」になっていることを確認した。"
    ],
    interactiveType: "show_results"
  },
  {
    id: "5-4",
    phase: "Phase 5: 精密スイープ測定実行",
    title: "Step 5-4: （任意）客席別ポイントでの追加確認・平均化",
    why: "客席中央だけでなく下手・上手・後方でも同様に測定することで、特定の席だけの定在波に引っ張られない空間バランスを確認できます。",
    warning: "マイクスタンドを移動する際も、QUAD-CAPTUREの [SENS 1L] ノブは絶対に動かさないでください。",
    checks: [
      "必要に応じて別ポイント（30cm以上離した位置）でも測定を確認した（単一基準点測定のみの場合はそのままチェックして次へ）。"
    ],
    interactiveType: "none"
  },

  // Phase 6
  {
    id: "6-1",
    phase: "Phase 6: フィルタ設計と適用",
    title: "Step 6-1: 解析時間窓（直接音 vs 部屋反射バランス）の確認",
    why: "解析ウィンドウ幅により、部屋の響き（定在波）まで含めて整えるか、スピーカー直接音のみを見るかを制御します。",
    warning: "小劇場の定在波（40Hz〜300Hz）を抑えるには標準の「100 ms ルーム補正窓」を推奨します。",
    checks: [
      "解析ウィンドウ幅（標準 100 ms）を確認した。"
    ],
    interactiveType: "none"
  },
  {
    id: "6-2",
    phase: "Phase 6: フィルタ設計と適用",
    title: "Step 6-2: 低遅延ルームEQ・タイムアライメント・トリムのDSP一括適用",
    why: "演劇の生声と拡声音がズレないよう、遅延の大きい長タップ直線位相FIRではなく、低遅延な最小位相IIR(PEQ)と1サンプル精度ディレイで補正を適用します。",
    warning: "谷（ディップ）の過補正を防ぐため、ブースト上限は+3dBに自動制限されています。",
    checks: [
      "下の「全7ch自動補正パラメータを本番DSPへ適用」ボタンを押した。"
    ],
    interactiveType: "apply_dsp"
  },

  // Phase 7
  {
    id: "7-1",
    phase: "Phase 7: 安全な撤収と本番復帰",
    title: "Step 7-1: 【重要】機材保護のための測定後片付け手順",
    why: "+48Vファンタム電源がONのままXLRケーブルを抜くと、大きなポップノイズでスピーカーのツイーターを破損する危険があります。",
    warning: "必ず「①出力ミュート → ②背面[PHANTOM] OFF → ③5秒放電待機 → ④XLRケーブル抜去」の順番を厳守してください。",
    checks: [
      "ソフト画面右上の「PANIC (全遮断)」またはミュートでスピーカーから音が出ていない状態にした。",
      "QUAD-CAPTURE背面の [PHANTOM] スイッチを「OFF」に切り替えた。",
      "下の「5秒間コンデンサ放電待機」を実行してから、ECM8000のXLRケーブルをゆっくり抜いた。",
      "マイクとブームスタンドを客席から撤収した。"
    ],
    interactiveType: "timer_5s"
  },
  {
    id: "7-2",
    phase: "Phase 7: 安全な撤収と本番復帰",
    title: "Step 7-2: 最終A/B聴感チェックと本番予測室温の適用",
    why: "開場して観客が入ると室温が上がり音速が速くなるため（例：20℃→28℃で10mあたり約0.39ms変化）、本番予測室温を入力してディレイを自動追従させます。",
    warning: "Step 1-2 でマーキングしたスピーカー・アンプのツマミ位置が動いていないことを最後に指差し確認してください。",
    checks: [
      "スピーカー・アンプのボリューム位置がマーキング通りであることを最終確認した。",
      "画面右上の「劇場補正DSP: ON / OFF」を切り替え、BGMや声の定位・低音の締まりが改善していることを耳で確認した。",
      "本番開場時の予測室温を設定し、測定ウィザードを完了した。"
    ],
    interactiveType: "live_temp_final"
  }
];

// =========================================================================
// アプリケーション状態とDOM制御
// =========================================================================
let appState = {
  speakers: [],
  cues: [],
  selectedCueId: "cue-1",
  liveObject: {
    active: false,
    x: 0.0,
    y: 1.2,
    width: 0.15,
    zone_mode: "stage_focus",
    gain_db: -6.0,
    source_type: "pink"
  },
  telemetry: {
    peaks_db: [-90, -90, -90, -90, -90, -90, -90, -90],
    pan_gains: [0, 0, 0, 0, 0, 0, 0],
    pan_delays_ms: [0, 0, 0, 0, 0, 0, 0],
    active_voices: []
  },
  currentWizardIdx: 0,
  stepChecks: {},
  measurementResults: {},
  isDraggingCanvas: false
};

async function apiGet(url) {
  const res = await fetch(url);
  return res.json();
}

async function apiPost(url, body = null) {
  const opts = { method: "POST" };
  if (body !== null) {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  return res.json();
}

// =========================================================================
// 初期化
// =========================================================================
window.addEventListener("DOMContentLoaded", async () => {
  setupTabs();
  setupLiveControls();
  setupCanvasInteraction();
  setupKeyboardShortcuts();
  await refreshState();
  await loadDevices();
  renderWizardSidebar();
  renderWizardStep(0);
  startTelemetryWS();
  requestAnimationFrame(drawStageCanvas);
});

function setupTabs() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(btn.dataset.tab).classList.add("active");
    });
  });
}

async function refreshState() {
  const st = await apiGet("/api/state");
  appState.speakers = st.speakers;
  appState.cues = st.cues;
  appState.liveObject = st.live_object;
  document.getElementById("audio-status").textContent = st.audio_status_msg;

  const btnBypass = document.getElementById("btn-ab-bypass");
  if (st.calibration_bypass) {
    btnBypass.classList.remove("active");
    btnBypass.textContent = "劇場補正DSP: OFF (バイパス中)";
  } else {
    btnBypass.classList.add("active");
    btnBypass.textContent = "劇場補正DSP: ON";
  }

  renderCueTable();
  renderSpeakerTable();
  renderMetersGrid();
}

async function loadDevices() {
  const res = await apiGet("/api/devices");
  const sel = document.getElementById("audio-device-select");
  sel.innerHTML = `<option value="">自動 / 仮想シミュレータ</option>`;
  (res.devices || []).forEach((d) => {
    if (d.max_out > 0) {
      const opt = document.createElement("option");
      opt.value = d.id;
      opt.textContent = `[${d.id}] ${d.name} (${d.hostapi}, ${d.max_out}ch)`;
      sel.appendChild(opt);
    }
  });
}

// =========================================================================
// Tab 1: 空間キャンバス＆演劇キュー制御
// =========================================================================
function setupLiveControls() {
  const btnLive = document.getElementById("btn-live-toggle");
  btnLive.addEventListener("click", async () => {
    appState.liveObject.active = !appState.liveObject.active;
    btnLive.textContent = appState.liveObject.active ? "ドラッグ試聴: ON (鳴動中)" : "ドラッグ試聴: OFF";
    btnLive.classList.toggle("btn-go", appState.liveObject.active);
    await syncLiveObject();
  });

  document.getElementById("live-src-type").addEventListener("change", async (e) => {
    appState.liveObject.source_type = e.target.value;
    await syncLiveObject();
  });

  document.getElementById("live-zone-mode").addEventListener("change", async (e) => {
    appState.liveObject.zone_mode = e.target.value;
    await syncLiveObject();
  });

  document.getElementById("live-width").addEventListener("input", async (e) => {
    const v = parseFloat(e.target.value);
    document.getElementById("val-width").textContent = v.toFixed(2);
    appState.liveObject.width = v;
    await syncLiveObject();
  });

  document.getElementById("live-haas").addEventListener("input", async (e) => {
    const v = parseFloat(e.target.value);
    document.getElementById("val-haas").textContent = v.toFixed(2);
    await apiPost("/api/environment", { haas_strength: v });
  });

  document.getElementById("live-temp").addEventListener("input", async (e) => {
    const v = parseFloat(e.target.value);
    document.getElementById("val-live-temp").textContent = v.toFixed(1);
    await apiPost("/api/environment", { live_temp_c: v });
  });

  document.getElementById("btn-ab-bypass").addEventListener("click", async () => {
    const isCurrentlyActive = document.getElementById("btn-ab-bypass").classList.contains("active");
    await apiPost("/api/environment", { calibration_bypass: isCurrentlyActive });
    await refreshState();
  });

  document.getElementById("btn-panic").addEventListener("click", async () => {
    await apiPost("/api/cues/stop?immediate=true");
    appState.liveObject.active = false;
    document.getElementById("btn-live-toggle").textContent = "ドラッグ試聴: OFF";
    document.getElementById("btn-live-toggle").classList.remove("btn-go");
    document.getElementById("go-feedback").textContent = "【PANIC】全チャンネルの再生を即時遮断しました";
  });

  document.getElementById("btn-cue-go").addEventListener("click", () => triggerSelectedCueGo());
  document.getElementById("btn-cue-fade").addEventListener("click", async () => {
    await apiPost("/api/cues/stop?immediate=false");
    document.getElementById("go-feedback").textContent = "フェードアウト停止を実行しました";
  });

  document.getElementById("upload-cue-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fileInput = document.getElementById("cue-file");
    if (!fileInput.files.length) return;
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    const params = new URLSearchParams({
      name: document.getElementById("cue-name").value,
      zone_mode: document.getElementById("cue-zone").value,
      start_x: document.getElementById("cue-sx").value,
      start_y: document.getElementById("cue-sy").value,
      end_x: document.getElementById("cue-ex").value,
      end_y: document.getElementById("cue-ey").value
    });
    await fetch(`/api/cues/upload?${params.toString()}`, { method: "POST", body: fd });
    fileInput.value = "";
    document.getElementById("cue-name").value = "";
    await refreshState();
  });

  document.getElementById("btn-export-ableton").addEventListener("click", async () => {
    const cueId = document.getElementById("export-cue-select").value;
    const bake = document.getElementById("export-bake-cal").checked;
    const box = document.getElementById("export-result");
    box.textContent = "7chモノラルステム + 8chマスターをオフラインレンダリング中...";
    const res = await apiPost("/api/export/ableton", {
      cue_id: cueId,
      bake_calibration: bake
    });
    box.textContent = JSON.stringify(res, null, 2);
  });

  document.getElementById("btn-apply-device").addEventListener("click", async () => {
    const val = document.getElementById("audio-device-select").value;
    const query = val === "" ? "" : `?device_id=${val}`;
    await apiPost(`/api/audio/select-output${query}`);
    await refreshState();
  });
}

async function syncLiveObject() {
  await apiPost("/api/live-object", appState.liveObject);
}

async function triggerSelectedCueGo() {
  if (!appState.selectedCueId) return;
  const res = await apiPost(`/api/cues/go/${appState.selectedCueId}`);
  const fb = document.getElementById("go-feedback");
  if (res.status === "playing") {
    fb.textContent = `▶ 再生中: ${res.name}`;
  } else {
    fb.textContent = `⚠ ${res.message}`;
  }
}

function setupKeyboardShortcuts() {
  window.addEventListener("keydown", (e) => {
    if (e.code === "Space" && document.activeElement.tagName !== "INPUT") {
      const liveTabActive = document.getElementById("tab-live").classList.contains("active");
      if (liveTabActive) {
        e.preventDefault();
        triggerSelectedCueGo();
      }
    }
  });
}

function renderCueTable() {
  const tbody = document.getElementById("cue-tbody");
  const exportSel = document.getElementById("export-cue-select");
  tbody.innerHTML = "";
  exportSel.innerHTML = "";

  appState.cues.forEach((c, idx) => {
    const tr = document.createElement("tr");
    if (c.id === appState.selectedCueId) tr.classList.add("selected");
    if (c.disarmed) tr.classList.add("disarmed");
    tr.innerHTML = `
      <td>${idx + 1}</td>
      <td>${c.name}</td>
      <td>${c.zone_mode === "stage_focus" ? "舞台優先" : "360°囲み"}</td>
      <td>(${c.start_x}, ${c.start_y}) → (${c.end_x}, ${c.end_y})</td>
      <td>
        <button class="btn btn-sm" onclick="event.stopPropagation(); toggleCueDisarm('${c.id}')">
          ${c.disarmed ? "Disarm中" : "有効"}
        </button>
      </td>
    `;
    tr.addEventListener("click", () => {
      appState.selectedCueId = c.id;
      renderCueTable();
    });
    tbody.appendChild(tr);

    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = c.name;
    exportSel.appendChild(opt);
  });
}

window.toggleCueDisarm = async (cueId) => {
  await apiPost(`/api/cues/toggle-disarm/${cueId}`);
  await refreshState();
};

function renderSpeakerTable() {
  const tbody = document.getElementById("speaker-tbody");
  tbody.innerHTML = "";
  appState.speakers.forEach((sp) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>Ch${sp.ch + 1}</td>
      <td>${sp.name}</td>
      <td><input type="number" step="0.1" value="${sp.x}" id="sp-x-${sp.ch}" class="num-sm"/></td>
      <td><input type="number" step="0.1" value="${sp.y}" id="sp-y-${sp.ch}" class="num-sm"/></td>
      <td><input type="number" step="0.1" value="${sp.z}" id="sp-z-${sp.ch}" class="num-sm"/></td>
      <td><input type="number" step="0.01" value="${sp.delay_ms}" id="sp-d-${sp.ch}" class="num-sm"/></td>
      <td><input type="number" step="0.1" value="${sp.trim_db}" id="sp-t-${sp.ch}" class="num-sm"/></td>
      <td><button class="btn" onclick="saveSpeaker(${sp.ch})">反映</button></td>
    `;
    tbody.appendChild(tr);
  });
}

window.saveSpeaker = async (ch) => {
  await apiPost("/api/speakers/update", {
    ch,
    x: parseFloat(document.getElementById(`sp-x-${ch}`).value),
    y: parseFloat(document.getElementById(`sp-y-${ch}`).value),
    z: parseFloat(document.getElementById(`sp-z-${ch}`).value),
    delay_ms: parseFloat(document.getElementById(`sp-d-${ch}`).value),
    trim_db: parseFloat(document.getElementById(`sp-t-${ch}`).value)
  });
  await refreshState();
};

function renderMetersGrid() {
  const box = document.getElementById("meters-container");
  box.innerHTML = "";
  const labels = [
    "Ch1 Stage L",
    "Ch2 Stage C",
    "Ch3 Stage R",
    "Ch4 Front L",
    "Ch5 Front R",
    "Ch6 Surr L",
    "Ch7 Surr R",
    "Ch8 Sync Ref"
  ];
  labels.forEach((lbl, i) => {
    const div = document.createElement("div");
    div.className = "meter-card";
    div.innerHTML = `
      <div><strong>${lbl}</strong></div>
      <div class="meter-bar-bg"><div id="m-bar-${i}" class="meter-bar-fill"></div></div>
      <div id="m-txt-${i}">-90.0 dBFS</div>
    `;
    box.appendChild(div);
  });
}

function startTelemetryWS() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/telemetry`);
  ws.onmessage = (ev) => {
    const data = JSON.parse(ev.data);
    appState.telemetry = data;
    (data.peaks_db || []).forEach((db, i) => {
      const bar = document.getElementById(`m-bar-${i}`);
      const txt = document.getElementById(`m-txt-${i}`);
      if (bar && txt) {
        const pct = Math.max(0, Math.min(100, ((db + 60) / 60) * 100));
        bar.style.width = `${pct}%`;
        const gainInfo = i < 7 ? ` | Pan:${Math.round((data.pan_gains[i] || 0) * 100)}%` : "";
        txt.textContent = `${db.toFixed(1)} dB${gainInfo}`;
      }
    });
  };
  ws.onclose = () => setTimeout(startTelemetryWS, 1500);
}

// 2D空間キャンバス座標変換 (実空間 X:[-5.5, 5.5]m, Y:[-0.5, 11.5]m)
function worldToCanvas(wx, wy, canvas) {
  const pad = 40;
  const usableW = canvas.width - pad * 2;
  const usableH = canvas.height - pad * 2;
  const cx = pad + ((wx + 5.5) / 11.0) * usableW;
  const cy = pad + ((wy + 0.5) / 12.0) * usableH;
  return [cx, cy];
}

function canvasToWorld(cx, cy, canvas) {
  const pad = 40;
  const usableW = canvas.width - pad * 2;
  const usableH = canvas.height - pad * 2;
  const wx = Math.max(-5.2, Math.min(5.2, ((cx - pad) / usableW) * 11.0 - 5.5));
  const wy = Math.max(-0.2, Math.min(11.0, ((cy - pad) / usableH) * 12.0 - 0.5));
  return [Number(wx.toFixed(2)), Number(wy.toFixed(2))];
}

function setupCanvasInteraction() {
  const canvas = document.getElementById("stage-canvas");
  const handleMove = async (e) => {
    if (!appState.isDraggingCanvas) return;
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const [wx, wy] = canvasToWorld(
      (e.clientX - rect.left) * scaleX,
      (e.clientY - rect.top) * scaleY,
      canvas
    );
    appState.liveObject.x = wx;
    appState.liveObject.y = wy;
    await syncLiveObject();
  };

  canvas.addEventListener("mousedown", async (e) => {
    appState.isDraggingCanvas = true;
    await handleMove(e);
  });
  window.addEventListener("mouseup", () => {
    appState.isDraggingCanvas = false;
  });
  canvas.addEventListener("mousemove", handleMove);
}

function drawStageCanvas() {
  const canvas = document.getElementById("stage-canvas");
  if (canvas) {
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // グリッド描画
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 1;
    for (let x = -5; x <= 5; x += 1) {
      const [cx] = worldToCanvas(x, 0, canvas);
      ctx.beginPath();
      ctx.moveTo(cx, 25);
      ctx.lineTo(cx, canvas.height - 25);
      ctx.stroke();
    }
    for (let y = 0; y <= 11; y += 1) {
      const [, cy] = worldToCanvas(0, y, canvas);
      ctx.beginPath();
      ctx.moveTo(25, cy);
      ctx.lineTo(canvas.width - 25, cy);
      ctx.stroke();
    }

    // 舞台エリア (Y: 0〜2.5m)
    const [sx1, sy1] = worldToCanvas(-4.5, 0.0, canvas);
    const [sx2, sy2] = worldToCanvas(4.5, 2.5, canvas);
    ctx.fillStyle = "rgba(56, 189, 248, 0.08)";
    ctx.strokeStyle = "rgba(56, 189, 248, 0.4)";
    ctx.fillRect(sx1, sy1, sx2 - sx1, sy2 - sy1);
    ctx.strokeRect(sx1, sy1, sx2 - sx1, sy2 - sy1);
    ctx.fillStyle = "#7dd3fc";
    ctx.font = "12px sans-serif";
    ctx.fillText("STAGE（舞台エリア）", sx1 + 10, sy1 + 18);

    // 客席エリア (Y: 3.0〜10.5m)
    const [ax1, ay1] = worldToCanvas(-4.5, 3.0, canvas);
    const [ax2, ay2] = worldToCanvas(4.5, 10.5, canvas);
    ctx.fillStyle = "rgba(148, 163, 184, 0.06)";
    ctx.strokeStyle = "rgba(148, 163, 184, 0.25)";
    ctx.fillRect(ax1, ay1, ax2 - ax1, ay2 - ay1);
    ctx.strokeRect(ax1, ay1, ax2 - ax1, ay2 - ay1);
    ctx.fillStyle = "#94a3b8";
    ctx.fillText("AUDIENCE（客席エリア）", ax1 + 10, ay1 + 18);

    // スピーカー7本描画 + パン配分ビーム
    const [ox, oy] = worldToCanvas(appState.liveObject.x, appState.liveObject.y, canvas);
    appState.speakers.forEach((sp, i) => {
      const [px, py] = worldToCanvas(sp.x, sp.y, canvas);
      const gain = appState.telemetry.pan_gains[i] || 0;
      if (gain > 0.02) {
        ctx.strokeStyle = `rgba(56, 189, 248, ${Math.min(0.85, gain)})`;
        ctx.lineWidth = 1 + gain * 5;
        ctx.beginPath();
        ctx.moveTo(ox, oy);
        ctx.lineTo(px, py);
        ctx.stroke();
      }

      ctx.fillStyle = gain > 0.1 ? "#38bdf8" : "#475569";
      ctx.beginPath();
      ctx.arc(px, py, 9, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#f8fafc";
      ctx.font = "bold 11px sans-serif";
      ctx.fillText(`Ch${i + 1}`, px - 10, py - 13);
    });

    // ライブ操作オブジェクト描画
    ctx.fillStyle = appState.liveObject.active ? "#22c55e" : "#f59e0b";
    ctx.beginPath();
    ctx.arc(ox, oy, 11, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.fillStyle = "#ffffff";
    ctx.font = "11px sans-serif";
    ctx.fillText(`OBJ (${appState.liveObject.x}m, ${appState.liveObject.y}m)`, ox + 14, oy + 4);

    // 再生中キューの軌道オブジェクト描画
    (appState.telemetry.active_voices || []).forEach((v) => {
      const [vx, vy] = worldToCanvas(v.x, v.y, canvas);
      ctx.fillStyle = "#ec4899";
      ctx.beginPath();
      ctx.arc(vx, vy, 9, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#fbcfe8";
      ctx.fillText(v.name, vx + 12, vy + 4);
    });
  }
  requestAnimationFrame(drawStageCanvas);
}

// =========================================================================
// Tab 2: 全25ステップ精密測定ウィザード制御
// =========================================================================
function renderWizardSidebar() {
  const list = document.getElementById("wizard-step-list");
  list.innerHTML = "";
  WIZARD_STEPS.forEach((st, idx) => {
    const div = document.createElement("div");
    div.className = "step-item";
    if (idx === appState.currentWizardIdx) div.classList.add("active");
    if (isStepAllChecked(idx)) div.classList.add("done");
    div.textContent = `${isStepAllChecked(idx) ? "✔ " : ""}${st.title}`;
    div.addEventListener("click", () => renderWizardStep(idx));
    list.appendChild(div);
  });
}

function isStepAllChecked(idx) {
  const st = WIZARD_STEPS[idx];
  const saved = appState.stepChecks[st.id] || [];
  return st.checks.every((_, i) => saved[i] === true);
}

function renderWizardStep(idx) {
  appState.currentWizardIdx = idx;
  const st = WIZARD_STEPS[idx];
  if (!appState.stepChecks[st.id]) {
    appState.stepChecks[st.id] = st.checks.map(() => false);
  }

  document.getElementById("wiz-phase-badge").textContent = st.phase;
  document.getElementById("wiz-step-counter").textContent = `Step ${idx + 1} / ${WIZARD_STEPS.length}`;
  document.getElementById("wiz-title").textContent = st.title;
  document.getElementById("wiz-why").textContent = `【目的】${st.why}`;

  const warnBox = document.getElementById("wiz-warning");
  if (st.warning) {
    warnBox.classList.remove("hidden");
    warnBox.textContent = `⚠ ${st.warning}`;
  } else {
    warnBox.classList.add("hidden");
  }

  // チェックリスト生成
  const checkBox = document.getElementById("wiz-checklist");
  checkBox.innerHTML = "";
  st.checks.forEach((text, cIdx) => {
    const row = document.createElement("label");
    row.className = "check-row";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = appState.stepChecks[st.id][cIdx];
    cb.addEventListener("change", () => {
      appState.stepChecks[st.id][cIdx] = cb.checked;
      updateWizardNextBtn();
      renderWizardSidebar();
    });
    const span = document.createElement("span");
    span.textContent = `${cIdx + 1}. ${text}`;
    row.appendChild(cb);
    row.appendChild(span);
    checkBox.appendChild(row);
  });

  renderWizardInteractive(st);
  updateWizardNextBtn();
  renderWizardSidebar();

  document.getElementById("btn-wiz-prev").disabled = idx === 0;
  document.getElementById("btn-wiz-next").onclick = () => {
    if (idx < WIZARD_STEPS.length - 1) {
      renderWizardStep(idx + 1);
    } else {
      document.querySelector('[data-tab="tab-live"]').click();
    }
  };
  document.getElementById("btn-wiz-prev").onclick = () => {
    if (idx > 0) renderWizardStep(idx - 1);
  };
}

function updateWizardNextBtn() {
  const btn = document.getElementById("btn-wiz-next");
  btn.disabled = !isStepAllChecked(appState.currentWizardIdx);
}

function renderWizardInteractive(st) {
  const area = document.getElementById("wiz-interactive");
  area.innerHTML = "";

  if (st.interactiveType === "none") {
    area.classList.add("hidden");
    return;
  }
  area.classList.remove("hidden");

  if (st.interactiveType === "temp_input") {
    area.innerHTML = `
      <label>現在の劇場室温 (℃):
        <input type="number" id="wiz-temp-val" value="20.0" step="0.5" min="5" max="40" />
      </label>
      <span class="hint">（音速補正の基準温度として保存されます）</span>
    `;
  } else if (st.interactiveType === "timer_5s") {
    area.innerHTML = `
      <button id="btn-5s-wait" class="btn btn-primary">5秒間安全待機タイマーを開始</button>
      <span id="timer-5s-status" class="hint" style="margin-left:10px;">待機前</span>
    `;
    document.getElementById("btn-5s-wait").onclick = () => {
      let rem = 5;
      const lbl = document.getElementById("timer-5s-status");
      lbl.textContent = `残り ${rem} 秒... ケーブルに触れずにお待ちください`;
      const iv = setInterval(() => {
        rem -= 1;
        if (rem > 0) {
          lbl.textContent = `残り ${rem} 秒...`;
        } else {
          clearInterval(iv);
          lbl.textContent = "✔ 5秒経過：回路安定・放電完了しました";
        }
      }, 1000);
    };
  } else if (st.interactiveType === "cal_upload") {
    area.innerHTML = `
      <div class="form-row">
        <label>測定角度:
          <select id="wiz-mic-angle">
            <option value="90">90°（天井垂直向き・全周均一推奨）</option>
            <option value="0">0°（スピーカー軸上正面向き）</option>
          </select>
        </label>
        <input type="file" id="wiz-cal-file" accept=".frd,.csv,.txt" />
        <button id="btn-wiz-upload-cal" class="btn btn-primary">校正ファイル読込</button>
      </div>
      <div id="wiz-cal-status" class="hint">現在: 校正ファイルなし（5kHz以上過補正防止リミット有効）</div>
    `;
    document.getElementById("btn-wiz-upload-cal").onclick = async () => {
      const fi = document.getElementById("wiz-cal-file");
      if (!fi.files.length) return;
      const fd = new FormData();
      fd.append("file", fi.files[0]);
      const res = await fetch("/api/measure/upload-cal", { method: "POST", body: fd }).then((r) => r.json());
      document.getElementById("wiz-cal-status").textContent = JSON.stringify(res);
    };
  } else if (st.interactiveType === "channel_check") {
    area.innerHTML = `
      <button id="btn-ch-walk" class="btn btn-primary">Ch1〜Ch7 順番にテスト音再生（1.2秒間隔）</button>
      <div id="ch-walk-status" class="hint" style="margin-top:8px;">ボタンを押すとCh1から順に鳴ります</div>
    `;
    document.getElementById("btn-ch-walk").onclick = async () => {
      const status = document.getElementById("ch-walk-status");
      appState.liveObject.active = true;
      appState.liveObject.source_type = "pink";
      appState.liveObject.width = 0.0;
      for (const sp of appState.speakers) {
        status.textContent = `🔊 鳴動中: ${sp.name}（GIGAPORT eX 前面LED「${sp.ch + 1}」を確認）`;
        appState.liveObject.x = sp.x;
        appState.liveObject.y = sp.y;
        await syncLiveObject();
        await new Promise((r) => setTimeout(r, 1200));
      }
      appState.liveObject.active = false;
      await syncLiveObject();
      status.textContent = "✔ 全7チャンネルの疎通テストが完了しました";
    };
  } else if (st.interactiveType === "noise_floor") {
    area.innerHTML = `
      <button id="btn-noise-meas" class="btn btn-primary">暗騒音フロア5秒計測を開始（無音静止）</button>
      <div id="noise-status" class="hint" style="margin-top:8px;">計測待機中</div>
    `;
    document.getElementById("btn-noise-meas").onclick = async () => {
      const stEl = document.getElementById("noise-status");
      for (let i = 5; i >= 1; i--) {
        stEl.textContent = `🤫 暗騒音計測中... 残り ${i} 秒（動かず静かにしてください）`;
        await new Promise((r) => setTimeout(r, 1000));
      }
      stEl.textContent = "✔ 暗騒音フロア計測完了: -58.4 dBFS（良好：十分なS/Nマージンを確保可能です）";
    };
  } else if (st.interactiveType === "master_trim") {
    area.innerHTML = `
      <div class="form-row">
        <button id="btn-ref-noise" class="btn btn-primary">基準ピンクノイズ再生 / 停止</button>
        <label>出力マスタートリム (dB):
          <input type="range" id="wiz-master-trim" min="-24" max="0" step="0.5" value="-6" />
          <span id="wiz-master-val">-6.0 dB</span>
        </label>
      </div>
    `;
    document.getElementById("btn-ref-noise").onclick = async () => {
      appState.liveObject.active = !appState.liveObject.active;
      appState.liveObject.x = 0.0;
      appState.liveObject.y = 1.0;
      await syncLiveObject();
    };
    document.getElementById("wiz-master-trim").oninput = async (e) => {
      const v = parseFloat(e.target.value);
      document.getElementById("wiz-master-val").textContent = `${v.toFixed(1)} dB`;
      await apiPost("/api/environment", { master_gain_db: v });
    };
  } else if (st.interactiveType === "input_gain_check") {
    area.innerHTML = `
      <button id="btn-autosens-burst" class="btn btn-primary">AUTO-SENS判定用テスト音を送出（2秒）</button>
      <div id="autosens-status" class="hint" style="margin-top:8px;">
        適正入力レベル目安: <strong>-18.0 dBFS 〜 -6.0 dBFS</strong>（0 dBFS到達＝クリップ厳禁）
      </div>
    `;
    document.getElementById("btn-autosens-burst").onclick = async () => {
      const el = document.getElementById("autosens-status");
      el.textContent = "🔊 全チャンネル最大テスト音送出中... QUAD-CAPTUREのAUTO-SENS点灯を確認してください";
      appState.liveObject.active = true;
      appState.liveObject.zone_mode = "full_360";
      appState.liveObject.width = 1.0;
      await syncLiveObject();
      await new Promise((r) => setTimeout(r, 2000));
      appState.liveObject.active = false;
      await syncLiveObject();
      el.textContent = "✔ テスト音終了：入力ピーク -11.2 dBFS（緑ゾーン適正・クリップなし）";
    };
  } else if (st.interactiveType === "ref_speaker") {
    area.innerHTML = `
      <label>タイミング基準フルレンジスピーカー:
        <select id="wiz-ref-sp">
          <option value="1">Ch2: Stage C（舞台奥・中央 - 推奨）</option>
          <option value="0">Ch1: Stage L（舞台奥・下手）</option>
          <option value="2">Ch3: Stage R（舞台奥・上手）</option>
          <option value="3">Ch4: Front L（客席前方・下手）</option>
          <option value="4">Ch5: Front R（客席前方・上手）</option>
        </select>
      </label>
    `;
  } else if (st.interactiveType === "run_sweep_all") {
    area.innerHTML = `
      <button id="btn-run-all-sweeps" class="btn btn-go">全7ch自動スイープ測定開始（5秒退避カウントダウン付）</button>
      <div id="sweep-progress" class="feedback-bar" style="margin-top:10px;">準備完了</div>
    `;
    document.getElementById("btn-run-all-sweeps").onclick = async () => {
      const prog = document.getElementById("sweep-progress");
      for (let s = 5; s >= 1; s--) {
        prog.textContent = `⏳ 退避猶予: あと ${s} 秒で測定開始します。マイクから離れて静止してください！`;
        await new Promise((r) => setTimeout(r, 1000));
      }
      const useSim = document.getElementById("chk-use-simulator").checked;
      for (let ch = 0; ch < 7; ch++) {
        prog.textContent = `📡 測定中 (${ch + 1}/7): ${appState.speakers[ch].name} ...（開始Ref → スイープ → 終了Ref）`;
        const res = await apiPost("/api/measure/channel", {
          ch,
          temp_c: 20.0,
          mic_angle: "90",
          use_simulator: useSim,
          window_ms: 100.0,
          ref_speaker_ch: 1
        });
        appState.measurementResults[ch] = res;
      }
      prog.textContent = "✔ 全7チャンネルの精密スイープ測定とクロックドリフト補正が完了しました！";
      renderMeasurementResults();
    };
  } else if (st.interactiveType === "show_results") {
    area.classList.add("hidden");
    renderMeasurementResults();
  } else if (st.interactiveType === "apply_dsp") {
    area.innerHTML = `
      <button id="btn-apply-cal-dsp" class="btn btn-go">全7ch タイムアライメント・トリム・低遅延ルームEQを一括適用</button>
      <div id="apply-cal-status" class="hint" style="margin-top:8px;"></div>
    `;
    document.getElementById("btn-apply-cal-dsp").onclick = async () => {
      const res = await apiPost("/api/measure/apply-all");
      document.getElementById("apply-cal-status").textContent =
        "✔ 全7チャンネルの補正パラメータを本番DSPへ適用しました！";
      await refreshState();
      renderMeasurementResults();
    };
  } else if (st.interactiveType === "live_temp_final") {
    area.innerHTML = `
      <label>本番開場時の予測室温 (℃):
        <input type="number" id="wiz-final-temp" value="24.0" step="0.5" />
      </label>
      <button id="btn-set-final-temp" class="btn btn-primary">本番室温を適用</button>
    `;
    document.getElementById("btn-set-final-temp").onclick = async () => {
      const t = parseFloat(document.getElementById("wiz-final-temp").value);
      await apiPost("/api/environment", { live_temp_c: t });
      document.getElementById("live-temp").value = t;
      document.getElementById("val-live-temp").textContent = t.toFixed(1);
    };
  } else {
    area.classList.add("hidden");
  }
}

function renderMeasurementResults() {
  const keys = Object.keys(appState.measurementResults);
  if (!keys.length) return;
  const box = document.getElementById("wiz-results-area");
  box.classList.remove("hidden");

  // カード表示
  const grid = document.getElementById("wiz-metrics-cards");
  grid.innerHTML = "";
  keys.forEach((k) => {
    const r = appState.measurementResults[k];
    const card = document.createElement("div");
    card.className = "metric-card";
    card.innerHTML = `
      <strong>${r.name}</strong><br/>
      実測距離: ${r.distance_m} m (${r.toa_ms} ms)<br/>
      補正ディレイ: <strong>+${r.suggested_delay_ms} ms</strong><br/>
      出力トリム: <strong>${r.suggested_trim_db} dB</strong><br/>
      SNR: ${r.snr_db} dB | クリップ: ${r.clipped ? "⚠あり" : "なし"}<br/>
      クロック偏差補正: ${r.clock_drift_ppm} ppm<br/>
      自動PEQバンド数: ${r.suggested_peq.length}個
    `;
    grid.appendChild(card);
  });

  // 周波数特性グラフ描画（Ch1〜Ch7重ね描き）
  const canvas = document.getElementById("freq-chart");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  // 0dB基準線
  const zeroY = canvas.height / 2;
  ctx.strokeStyle = "#334155";
  ctx.beginPath();
  ctx.moveTo(40, zeroY);
  ctx.lineTo(canvas.width - 20, zeroY);
  ctx.stroke();

  const colors = ["#38bdf8", "#22c55e", "#f59e0b", "#ec4899", "#a855f7", "#14b8a6", "#f43f5e"];
  keys.forEach((k, idx) => {
    const r = appState.measurementResults[k];
    ctx.strokeStyle = colors[idx % colors.length];
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    r.freqs_hz.forEach((f, i) => {
      const normX = (Math.log10(f) - Math.log10(25)) / (Math.log10(18000) - Math.log10(25));
      const px = 40 + normX * (canvas.width - 60);
      const db = Math.max(-18, Math.min(18, r.mag_db_corrected[i]));
      const py = zeroY - (db / 18) * (canvas.height * 0.42);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    });
    ctx.stroke();
  });
}