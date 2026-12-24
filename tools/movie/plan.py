"""What changes in each movie: shot by shot, the frames it needs and the frames it returns."""
import captions
import shots
import subtitles

# (first frame to read, last, function of {number: picture} -> {number: new picture})
CINZEL, ROUND, SERIF = 'CinzelDecorative-Black.ttf', 'Fredoka.ttf', 'CrimsonPro-Bold.ttf'
MOVIES = {
    'MOV/MISA04.STR': [
        (412, 451, lambda f: shots.stone_sign(f, 412, 451, 432, [(142, 52), (252, 10), (276, 206), (134, 206)], [
            ('PRIVATE', SERIF, 13, 0, 1.5, 70, 38), ('HONAN', SERIF, 29, 0, 1, 70, 70), ('ACADEMY', SERIF, 24, 0, .5, 70, 98),
            ('ELEMENTARY', SERIF, 15, 0, 1, 70, 124), ('SCHOOL', SERIF, 15, 0, 1, 70, 142)],
            [(139, 51), (252, 6), (279, 200), (132, 214)], (140, 160))),
    ],
    'MOV/MISAOP.STR': [
        (254, 362, lambda f: shots.logo(f, 255, (271, 277), 285, (288, 343), 361, 16, 304, 98)),
    ],
    'MOV/MISA07.STR': [
        (160, 224, lambda f: shots.fading_caption(f, 'Gymnasium', (112, 152, 208, 186), 166, 167, (177, 197), 214, 177, after=216)),
        (278, 343, lambda f: shots.fading_caption(f, "Indoor Pool", (92, 152, 228, 186), 283, 284, (295, 316), 331, 177, after=335)),
        (472, 512, lambda f: shots.fading_caption(f, 'Martial Arts Hall', (112, 150, 208, 188), 511, 473, (473, 499), 509, 177, people=True)),
        (585, 645, lambda f: shots.fading_caption(f, "Girls' Locker Room", (92, 152, 228, 186), 590, 591, (601, 624), 635, 177, after=638)),
        (690, 725, lambda f: shots.black_sign(f, 690, 725, [('AV Room', ROUND, 52, 500, 1, 132, 65)],
                                              [(29, 63), (290, 29), (288, 141), (29, 158)], (260, 95))),
    ],
    'MOV/MISA08.STR': [
        (1, 74, lambda f: shots.fading_caption(f, 'Royal Palace, Spain', (92, 156, 228, 184), 5, 6, (14, 53), 64, 177, after=66)),
        (280, 347, lambda f: shots.ticker(f, 295, 347, 346, (49, 151, 283, 174), 'Spanish Princess Kidnapped!', 17.5, 168, 44, 4.65)),
    ],
}
for _name in captions.SPEECH:        # the frames that only get a subtitle
    _shots = MOVIES.setdefault(_name, [])
    _taken = {n for first, last, _ in _shots for n in range(first, last + 1)}
    _shots += [(first, last, lambda f: {}) for first, last in subtitles.runs(_name, _taken)]
