# かんたん MP3 変換

Windows上で音声・動画ファイルをMP3に変換する、個人利用向けデスクトップアプリです。ファイルはPC内で処理し、選択したフォルダに保存します。

## 主な機能

- 複数ファイルの一括変換
- MP3の保存先フォルダ指定
- 128〜320 kbpsのビットレート選択（初期値: 192 kbps）
- 変換状況の表示とキャンセル
- 同名の出力ファイルがある場合は別名で保存

## 起動方法

1. Python 3.10以降をインストールします。
2. FFmpegをインストールし、`ffmpeg` コマンドをPATHに追加します。
   - または、`tools/ffmpeg/bin/ffmpeg.exe` に配置します。
3. このフォルダで次を実行します。

```powershell
python app.py
```

アプリにPythonライブラリの追加インストールは不要です。FFmpegが見つからない場合は、変換開始時にエラーを表示します。

## GitHubで管理する

このフォルダはGitリポジトリとして初期化済みです。GitHubで空のリポジトリを作成し、そのURLを設定してからpushします。

```powershell
git remote add origin <GitHubリポジトリのURL>
git branch -M main
git add app.py README.md .gitignore
git commit -m "Create MP3 converter app"
git push -u origin main
```


